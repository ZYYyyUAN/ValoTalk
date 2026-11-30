"""UI 响应测量；不保存配置，不启动更新和遥控。--capture 启动模型和音频采集。"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--capture', action='store_true')
    parser.add_argument('--screenshots', action='store_true')
    args = parser.parse_args()

    import tkinter as tk
    from valotalk.config import CONFIG
    CONFIG.save = lambda: None
    from valotalk.app import App
    from valotalk import ui_theme as ui

    for name in ('_bind_hotkeys', '_start_remote', '_autostart',
                 '_check_permission', '_check_update_async',
                 '_load_thanks', '_maybe_prompt_cloud_asr'):
        setattr(App, name, lambda self: None)
    app = App()
    app.root.deiconify()
    errors = []
    app.root.report_callback_exception = lambda *error: errors.append(str(error))

    def settle(ms):
        app.root.after(ms, app.root.quit)
        app.root.mainloop()

    def measure(label, action):
        gaps = []
        previous = time.perf_counter()
        pending = None

        def beat():
            nonlocal previous, pending
            now = time.perf_counter()
            gaps.append((now - previous) * 1000)
            previous = now
            pending = app.root.after(16, beat)

        beat()
        action()
        settle(1000)
        app.root.after_cancel(pending)
        print(f'flat {label}: max_ui_gap_ms={max(gaps):.1f}', flush=True)
        settle(200)
        def check_layout(widget):
            if isinstance(widget, ui.RoundCard) and widget.winfo_ismapped() and (str(widget).startswith(str(app.page_inner)) or str(widget).startswith(str(app.log_pane))):
                assert abs(widget.body.winfo_width() - max(1, widget.winfo_width() - widget.pad * 2)) <= 1, (widget.winfo_geometry(), widget.body.winfo_geometry())
                assert abs(widget.body.winfo_height() - max(1, widget.winfo_height() - widget.pad * 2 - widget.bottom_band)) <= 1
            for child in widget.winfo_children():
                check_layout(child)
        check_layout(app.root)


    try:
        original_clipboard = None
        try:
            original_clipboard = app.root.clipboard_get()
        except tk.TclError:
            pass
        if args.capture:
            # 测采集负载，不把测试期间的系统声音送到云端识别。
            app.flags['team'] = False
            app.start()
            settle(35000)
            print('capture:', {k: (v.running, v.error) for k, v in app._sources.items()}, flush=True)
            print('asr:', app.asr.status, flush=True)
        else:
            settle(2500)
        for _ in range(2):
            for page in ('cfg', 'home', 'about'):
                measure(page, lambda page=page: app._show_page(page))
                if args.screenshots:
                    import mss
                    from PIL import Image
                    with mss.MSS() as screen:
                        shot = screen.grab({'left': app.root.winfo_rootx(), 'top': app.root.winfo_rooty(),
                                            'width': app.root.winfo_width(), 'height': app.root.winfo_height()})
                    Image.frombytes('RGB', shot.size, shot.rgb).save(Path(__file__).resolve().parent.parent / 'cache' / f'ui_flat_{page}.png')
        unmapped = []
        pages = (app.page_home, app.page_cfg, app.page_about)
        for page in pages:
            page.bind('<Unmap>', lambda event: unmapped.append(str(event.widget)), add=True)
        app._show_page('cfg')
        settle(200)
        app._page_canvas.yview_moveto(0.4)
        settle(200)
        saved = app._page_canvas.yview()
        for key in ('home', 'about', 'cfg', 'cfg'):
            app._show_page(key)
            settle(100)
        assert app._page_canvas.yview() == saved, 'Page scroll position changed'
        assert not unmapped, unmapped
        print('mapping state:', app.root.state(), 'root:', app.root.winfo_ismapped(),
              'hosts:', [(k, host.winfo_ismapped(), canvas.winfo_ismapped(), inner.winfo_ismapped())
                         for k, (host, inner, canvas) in app._page_views.items()], flush=True)
        assert all(page.winfo_ismapped() for page in pages), [(str(p), p.winfo_ismapped(), p.winfo_geometry()) for p in pages]
        print('page stacking / scroll preservation: PASS', flush=True)
        measure('resize', lambda: app.root.geometry('1160x870'))
        measure('scroll', lambda: app._page_canvas.yview_scroll(3, 'units'))
        measure('move', lambda: [app.root.after(i * 25, lambda i=i: app.root.geometry(f'+{140+i*5}+100')) for i in range(15)])
        assert all(image.width() * image.height() <= 65536 for image in ui._img_cache.values()), 'Large background images remain'
        measure('restore', lambda: (app.root.iconify(), app.root.after(150, lambda: app.root.deiconify())))
        print("dense log test start", flush=True)
        for i in range(2000):
            app.txt.append(f'日志容量测试 {i}: 保持换行、滚动与窗口操作正常。')
        print('dense log append complete', flush=True)
        measure('resize_with_2000_logs', lambda: app.root.geometry('1040x780'))
        measure('maximize', lambda: app.root.state('zoomed'))
        measure('unmaximize', lambda: app.root.state('normal'))
        assert not app.root.bind('<Motion>'), 'Custom resize handler remains'
        assert not errors, errors
        print('callbacks/hover/layout/move/restore: PASS', flush=True)
        if not args.capture:
            # 只验证启动窗口行为，不开启音频、模型与工作队列。
            for name in ('_boot_bg', '_asr_worker', '_post_worker', '_start_chat_loop'):
                setattr(app, name, lambda: None)
            app._set('ui.hide_on_start', False, save=False)
            app.start()
            settle(200)
            assert app.root.winfo_viewable(), 'Start unexpectedly hid main window'
            app.stop()
            app._set('ui.hide_on_start', True, save=False)
            app.start()
            settle(200)
            assert not app.root.winfo_viewable()
            assert app._mini_bar.winfo_viewable()
            assert not app._mini_bar.overrideredirect(), 'Mini bar lost native frame'
            app._hide_mini_bar()
            settle(200)
            assert app.root.winfo_viewable()
            app.stop()
            app._put_clipboard('定制合并剪贴板测试')
            assert app.root.clipboard_get() == '定制合并剪贴板测试'
            print('optional mini bar / native restore / clipboard: PASS', flush=True)
    finally:
        if original_clipboard is not None:
            app.root.clipboard_clear()
            app.root.clipboard_append(original_clipboard)
        app.shutdown()


if __name__ == '__main__':
    main()
