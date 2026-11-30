// Standalone feasibility probe; not integrated into ValoTalk.
// Build in an x64 Developer Command Prompt; link user32 d3d11 dxgi d2d1 dwrite dcomp ole32.
// Starts hidden; --visible shows without activation. Closes after 70 seconds or WM_CLOSE.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d2d1_1.h>
#include <dwrite.h>
#include <dcomp.h>
#include <wrl/client.h>
#include <cstdio>
#include <fstream>
using Microsoft::WRL::ComPtr;
#define CHECK(call) do { HRESULT hr=(call); if(FAILED(hr)) { std::printf("FAIL %s HRESULT=0x%08lx\n",#call,static_cast<unsigned long>(hr)); return 1; } } while(0)
LRESULT CALLBACK WindowProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if(msg==WM_NCHITTEST) return HTTRANSPARENT;
    if(msg==WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    if(msg==WM_TIMER) { DestroyWindow(hwnd); return 0; }
    if(msg==WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProc(hwnd,msg,wp,lp);
}
int wmain(int argc,wchar_t** argv) {
    SetProcessDPIAware();
    CHECK(CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED));
    HINSTANCE instance=GetModuleHandle(nullptr);
    WNDCLASS wc={};wc.lpfnWndProc=WindowProc;wc.hInstance=instance;wc.lpszClassName=L"ValoTalkDirectCompositionProbe";
    if(!RegisterClass(&wc)) return 2;
    const UINT width=1040,height=100;
    HWND hwnd=CreateWindowEx(WS_EX_TOPMOST|WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TRANSPARENT|WS_EX_NOREDIRECTIONBITMAP,
        wc.lpszClassName,L"ValoTalk DirectComposition probe",WS_POPUP,
        (GetSystemMetrics(SM_CXSCREEN)-width)/2,GetSystemMetrics(SM_CYSCREEN)-height-100,width,height,
        nullptr,nullptr,instance,nullptr);
    if(!hwnd) return 3;
    ComPtr<ID3D11Device> d3d;ComPtr<ID3D11DeviceContext> d3dContext;
    CHECK(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
        nullptr,0,D3D11_SDK_VERSION,&d3d,nullptr,&d3dContext));
    ComPtr<IDXGIDevice> dxgi;CHECK(d3d.As(&dxgi));
    ComPtr<IDXGIAdapter> adapter;CHECK(dxgi->GetAdapter(&adapter));
    ComPtr<IDXGIFactory2> factory;CHECK(adapter->GetParent(IID_PPV_ARGS(&factory)));
    DXGI_SWAP_CHAIN_DESC1 desc={};desc.Width=width;desc.Height=height;desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.SampleDesc.Count=1;desc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;desc.BufferCount=2;
    desc.Scaling=DXGI_SCALING_STRETCH;desc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;desc.AlphaMode=DXGI_ALPHA_MODE_PREMULTIPLIED;
    ComPtr<IDXGISwapChain1> swap;CHECK(factory->CreateSwapChainForComposition(d3d.Get(),&desc,nullptr,&swap));
    ComPtr<ID2D1Factory1> d2dFactory;D2D1_FACTORY_OPTIONS options={};
    CHECK(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED,__uuidof(ID2D1Factory1),&options,reinterpret_cast<void**>(d2dFactory.GetAddressOf())));
    ComPtr<ID2D1Device> d2dDevice;CHECK(d2dFactory->CreateDevice(dxgi.Get(),&d2dDevice));
    ComPtr<ID2D1DeviceContext> ctx;CHECK(d2dDevice->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE,&ctx));
    ComPtr<IDXGISurface> surface;CHECK(swap->GetBuffer(0,IID_PPV_ARGS(&surface)));
    D2D1_BITMAP_PROPERTIES1 props={};props.pixelFormat={DXGI_FORMAT_B8G8R8A8_UNORM,D2D1_ALPHA_MODE_PREMULTIPLIED};
    props.dpiX=96;props.dpiY=96;props.bitmapOptions=D2D1_BITMAP_OPTIONS_TARGET|D2D1_BITMAP_OPTIONS_CANNOT_DRAW;
    ComPtr<ID2D1Bitmap1> bitmap;CHECK(ctx->CreateBitmapFromDxgiSurface(surface.Get(),&props,&bitmap));ctx->SetTarget(bitmap.Get());
    ComPtr<IDWriteFactory> write;CHECK(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED,__uuidof(IDWriteFactory),reinterpret_cast<IUnknown**>(write.GetAddressOf())));
    ComPtr<IDWriteTextFormat> format;CHECK(write->CreateTextFormat(L"Microsoft YaHei UI",nullptr,DWRITE_FONT_WEIGHT_BOLD,DWRITE_FONT_STYLE_NORMAL,DWRITE_FONT_STRETCH_NORMAL,28,L"zh-cn",&format));
    ComPtr<ID2D1SolidColorBrush> bg,fg;CHECK(ctx->CreateSolidColorBrush(D2D1::ColorF(0.0f,0.08f,0.18f,0.85f),&bg));
    CHECK(ctx->CreateSolidColorBrush(D2D1::ColorF(0.3f,0.95f,1.0f,1.0f),&fg));
    ctx->BeginDraw();ctx->Clear(D2D1::ColorF(0,0.0f));ctx->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE);
    ctx->FillRectangle(D2D1::RectF(0,0,float(width),float(height)),bg.Get());
    const wchar_t* text=L"DirectComposition 字幕测试｜不改游戏、不注入";
    ctx->DrawText(text,static_cast<UINT32>(wcslen(text)),format.Get(),D2D1::RectF(18,25,float(width)-18,90),fg.Get());
    CHECK(ctx->EndDraw());
    // Read back our own test surface so display failure can be distinguished from drawing failure.
    ComPtr<ID3D11Texture2D> texture;CHECK(swap->GetBuffer(0,IID_PPV_ARGS(&texture)));
    D3D11_TEXTURE2D_DESC td={};texture->GetDesc(&td);td.Usage=D3D11_USAGE_STAGING;td.BindFlags=0;td.CPUAccessFlags=D3D11_CPU_ACCESS_READ;td.MiscFlags=0;
    ComPtr<ID3D11Texture2D> staging;CHECK(d3d->CreateTexture2D(&td,nullptr,&staging));d3dContext->CopyResource(staging.Get(),texture.Get());
    D3D11_MAPPED_SUBRESOURCE mapped={};CHECK(d3dContext->Map(staging.Get(),0,D3D11_MAP_READ,0,&mapped));
    {std::ofstream out("dcomp_probe.bgra",std::ios::binary);out.write(reinterpret_cast<const char*>(&width),4);out.write(reinterpret_cast<const char*>(&height),4);
     for(UINT y=0;y<height;++y) out.write(static_cast<const char*>(mapped.pData)+y*mapped.RowPitch,width*4);}
    d3dContext->Unmap(staging.Get(),0);
    CHECK(swap->Present(0,0));
    ComPtr<IDCompositionDevice> composition;CHECK(DCompositionCreateDevice(dxgi.Get(),IID_PPV_ARGS(&composition)));
    ComPtr<IDCompositionTarget> target;CHECK(composition->CreateTargetForHwnd(hwnd,TRUE,&target));
    ComPtr<IDCompositionVisual> visual;CHECK(composition->CreateVisual(&visual));CHECK(visual->SetContent(swap.Get()));CHECK(target->SetRoot(visual.Get()));CHECK(composition->Commit());
    CHECK(composition->WaitForCommitCompletion());
    std::printf("READY hwnd=%llu\n",static_cast<unsigned long long>(reinterpret_cast<UINT_PTR>(hwnd)));std::fflush(stdout);
    if(argc>1 && wcscmp(argv[1],L"--visible")==0) ShowWindow(hwnd,SW_SHOWNOACTIVATE);
    SetTimer(hwnd,1,70000,nullptr);
    MSG message;while(GetMessage(&message,nullptr,0,0)>0){TranslateMessage(&message);DispatchMessage(&message);}
    CoUninitialize();return 0;
}
