using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Shibei {
    internal sealed class SidebarCaptionHint : Form {
        const string Label="展开/收起侧栏";
        const string Shortcut="Ctrl+Shift+S";
        readonly Font labelFont, keyFont;
        readonly float scale;
        readonly int keyWidth;

        internal SidebarCaptionHint(float scale, bool isolated) {
            this.scale = scale;
            Text=Label+" · "+Shortcut;
            FormBorderStyle=FormBorderStyle.None;
            ShowInTaskbar=false;
            StartPosition=FormStartPosition.Manual;
            AutoScaleMode=AutoScaleMode.None;
            DoubleBuffered=true;
            BackColor=Color.FromArgb(38,43,53);
            labelFont=new Font("Microsoft YaHei UI",13f*scale,FontStyle.Regular,GraphicsUnit.Pixel);
            keyFont=new Font("Segoe UI",12f*scale,FontStyle.Regular,GraphicsUnit.Pixel);
            keyWidth=TextRenderer.MeasureText(Shortcut,keyFont).Width+Px(12);
            int labelWidth=TextRenderer.MeasureText(Label,labelFont).Width;
            ClientSize=new Size(Px(32)+labelWidth+keyWidth,Px(30));
            using(var shape=RoundedRectangle(ClientRectangle,Px(11))) Region=new Region(shape);
            if(isolated) Opacity=0;
        }
        int Px(float n) { return Math.Max(1,(int)Math.Round(n*scale)); }
        static GraphicsPath RoundedRectangle(Rectangle rect,int radius) {
            var path=new GraphicsPath();
            int d=radius*2;
            path.AddArc(rect.Left,rect.Top,d,d,180,90);
            path.AddArc(rect.Right-d,rect.Top,d,d,270,90);
            path.AddArc(rect.Right-d,rect.Bottom-d,d,d,0,90);
            path.AddArc(rect.Left,rect.Bottom-d,d,d,90,90);
            path.CloseFigure();
            return path;
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                var options=base.CreateParams;
                options.ExStyle|=0x08000000|0x00000080|0x00000020; // No activation, taskbar or hit testing.
                return options;
            }
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x0084) { m.Result=new IntPtr(-1); return; } // HTTRANSPARENT
            if(m.Msg==0x0021) { m.Result=new IntPtr(3); return; }
            base.WndProc(ref m);
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);
            e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
            int left=Px(12);
            var keyRect=new Rectangle(Width-Px(6)-keyWidth,Px(5),keyWidth,Height-Px(10));
            var labelRect=new Rectangle(left,0,keyRect.Left-left-Px(5),Height);
            using(var brush=new SolidBrush(Color.FromArgb(80,86,96)))
            using(var shape=RoundedRectangle(keyRect,Px(7))) e.Graphics.FillPath(brush,shape);
            var flags=TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPadding;
            TextRenderer.DrawText(e.Graphics,Label,labelFont,labelRect,Color.White,flags);
            TextRenderer.DrawText(e.Graphics,Shortcut,keyFont,keyRect,Color.White,flags|TextFormatFlags.HorizontalCenter);
        }
        protected override void Dispose(bool disposing) {
            if(disposing) { labelFont.Dispose(); keyFont.Dispose(); }
            base.Dispose(disposing);
        }
    }

    // Only the left caption slot is painted by us. The owned, no-activate
    // surface stays in the reader's z-order and leaves the OS frame intact.
    internal sealed class SidebarCaptionButton : Form {
        internal static readonly Color Surface=Color.FromArgb(243,245,249);
        internal Action Toggle;
        internal Action<Point> SystemMenu;
        readonly Timer hoverTimer;
        readonly bool isolated;
        SidebarCaptionHint hint;
        bool hovered, pressed;

        internal SidebarCaptionButton(bool isolated) {
            this.isolated=isolated;
            Text="侧栏切换";
            AccessibleName="展开或收起侧栏";
            FormBorderStyle=FormBorderStyle.None;
            ControlBox=false;
            ShowInTaskbar=false;
            StartPosition=FormStartPosition.Manual;
            AutoScaleMode=AutoScaleMode.None;
            BackColor=Surface;
            DoubleBuffered=true;
            hoverTimer=new Timer { Interval=350 };
            hoverTimer.Tick+=delegate {
                hoverTimer.Stop();
                if(hovered&&!pressed&&Visible) ShowHint();
            };
            if (isolated) Opacity=0;
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                var options=base.CreateParams;
                options.ExStyle|=0x08000000|0x00000080; // WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                return options;
            }
        }
        protected override void WndProc(ref Message m) {
            ReaderWindow.PreventActivation(ref m);
            if (m.Msg==0x0021) { m.Result=new IntPtr(3); return; } // WM_MOUSEACTIVATE
            base.WndProc(ref m);
        }
        internal static void DrawGlyph(Graphics g,float x,float y,float size) {
            var saved=g.Save();
            try {
                g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                g.TranslateTransform(x,y);
                g.ScaleTransform(size/16f,size/16f);
                using(var path=new System.Drawing.Drawing2D.GraphicsPath())
                using(var pen=new Pen(Color.FromArgb(78,91,110),1.25f)) {
                    path.AddArc(1.5f,2.5f,4,4,180,90);
                    path.AddArc(10.5f,2.5f,4,4,270,90);
                    path.AddArc(10.5f,9.5f,4,4,0,90);
                    path.AddArc(1.5f,9.5f,4,4,90,90);
                    path.CloseFigure();
                    g.DrawPath(pen,path);
                    g.DrawLine(pen,6,2.5f,6,13.5f);
                }
            } finally { g.Restore(saved); }
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);
            if (hovered) {
                e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
                float diameter=Math.Min(ClientSize.Width,ClientSize.Height)*.89f;
                using(var brush=new SolidBrush(pressed?Color.FromArgb(217,222,230):Color.FromArgb(231,235,241)))
                    e.Graphics.FillEllipse(brush,(Width-diameter)/2,(Height-diameter)/2,diameter,diameter);
            }
            float size=Math.Min(ClientSize.Width,ClientSize.Height)*.59f;
            DrawGlyph(e.Graphics,(ClientSize.Width-size)/2,(ClientSize.Height-size)/2,size);
        }
        void ShowHint() {
            if(hint!=null) return;
            using(var graphics=CreateGraphics()) hint=new SidebarCaptionHint(graphics.DpiX/96f,isolated);
            var work=Screen.FromControl(this).WorkingArea;
            int gap=Math.Max(3,Height/7);
            int x=Math.Max(work.Left,Math.Min(Left+gap,work.Right-hint.Width));
            int y=Bottom+gap;
            if(y+hint.Height>work.Bottom) y=Math.Max(work.Top,Top-gap-hint.Height);
            hint.Location=new Point(x,y);
            hint.Show(this);
        }
        internal void DismissHint() {
            if(hoverTimer!=null) hoverTimer.Stop();
            if(hint!=null) { hint.Dispose(); hint=null; }
        }
        void SetHovered(bool value) {
            if(hovered==value) return;
            hovered=value;
            DismissHint();
            if(hovered&&!pressed&&Visible) hoverTimer.Start();
            Invalidate();
        }
        protected override void OnMouseEnter(EventArgs e) {
            base.OnMouseEnter(e); SetHovered(true);
        }
        protected override void OnMouseMove(MouseEventArgs e) {
            base.OnMouseMove(e);
            SetHovered(ClientRectangle.Contains(e.Location));
        }
        protected override void OnMouseLeave(EventArgs e) {
            base.OnMouseLeave(e); SetHovered(false);
        }
        protected override void OnMouseDown(MouseEventArgs e) {
            base.OnMouseDown(e);
            DismissHint();
            if(e.Button==MouseButtons.Left) { hovered=true; pressed=true; Capture=true; Invalidate(); }
        }
        protected override void OnMouseUp(MouseEventArgs e) {
            base.OnMouseUp(e);
            if(e.Button==MouseButtons.Right) { SystemMenu(PointToScreen(e.Location)); return; }
            if(e.Button!=MouseButtons.Left) return;
            bool clicked=pressed&&ClientRectangle.Contains(e.Location);
            pressed=false; Capture=false; Invalidate();
            if(clicked) Toggle();
        }
        protected override void OnMouseCaptureChanged(EventArgs e) {
            base.OnMouseCaptureChanged(e);
            if(pressed&&!Capture) { pressed=false; Invalidate(); }
        }
        protected override void OnVisibleChanged(EventArgs e) {
            base.OnVisibleChanged(e);
            if(!Visible) { DismissHint(); hovered=false; pressed=false; Capture=false; }
        }
        protected override void OnLocationChanged(EventArgs e) {
            base.OnLocationChanged(e);
            DismissHint();
        }
        protected override void OnSizeChanged(EventArgs e) {
            base.OnSizeChanged(e);
            DismissHint();
        }
        protected override void Dispose(bool disposing) {
            if(disposing) {
                DismissHint();
                if(hoverTimer!=null) hoverTimer.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal sealed partial class ReaderWindow : Form {
        [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
        [DllImport("user32.dll")] static extern uint GetDpiForSystem();
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
        readonly WebView2 browser = new WebView2();
        readonly CoreWebView2Environment environment;
        readonly Backend service;
        readonly Action<string> command;
        readonly Action<Exception> failed;
        readonly bool mini;
        readonly string stateFile;
        bool initializing, full, placed, maximize;
        bool sidebarAvailable;
        IntPtr panelIcon;
        SidebarCaptionButton captionButton;
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr icon);
        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
        [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr hwnd, int attribute, out NativeRect rect, int size);

        void StyleCaption() {
            if (mini || !IsHandleCreated) return;
            // Keep the window's accessible title and taskbar name. The native
            // caption itself uses a quiet, matching text/background color.
            int color=ColorTranslator.ToWin32(SidebarCaptionButton.Surface);
            int bg=DwmSetWindowAttribute(Handle,35,ref color,sizeof(int)); // DWMWA_CAPTION_COLOR
            int fg=DwmSetWindowAttribute(Handle,36,ref color,sizeof(int)); // DWMWA_TEXT_COLOR
            if (bg!=0 || fg!=0) Text=""; // Compatibility with older Windows.
        }

        void ToggleSidebar() {
            var core=browser.CoreWebView2;
            if(core==null || !service.IsPage(core.Source)) return;
            if(!service.Isolated) Activate();
            core.PostWebMessageAsString("sidebar:toggle");
        }
        void PositionCaptionButton() {
            if (mini || !IsHandleCreated || IsDisposed || Disposing) return;
            if (!sidebarAvailable || full || !Visible || WindowState==FormWindowState.Minimized) {
                if(captionButton!=null && !captionButton.IsDisposed) captionButton.Hide();
                return;
            }
            var client=PointToScreen(Point.Empty);
            NativeRect frame;
            if(DwmGetWindowAttribute(Handle,9,out frame,Marshal.SizeOf(typeof(NativeRect)))!=0)
                return;
            int top=frame.Top+Px(2);
            int height=client.Y-top;
            if(height<Px(18)) return;
            if(captionButton==null || captionButton.IsDisposed) {
                captionButton=new SidebarCaptionButton(service.Isolated);
                captionButton.Toggle=ToggleSidebar;
                captionButton.SystemMenu=point=>SendMessage(Handle,0x00a5,new IntPtr(3),new IntPtr((point.Y<<16)|(point.X&0xffff)));
            }
            var bounds=new Rectangle(client.X,top,Px(30),height);
            if(captionButton.Bounds!=bounds) captionButton.Bounds=bounds;
            if(!captionButton.Visible) captionButton.Show(this);
        }
        // Use only the small caption slot. Leave the taskbar, tray and Alt+Tab
        // icons alone, and keep the native resize frame and caption buttons.
        void SetSidebarIcon(bool enabled) {
            sidebarAvailable = enabled;
            if (!IsHandleCreated || mini || IsDisposed) return;
            IntPtr previous = panelIcon;
            panelIcon = IntPtr.Zero;
            if (enabled) {
                int size = Px(16);
                using (var image = new Bitmap(size, size))
                using (var g = Graphics.FromImage(image)) {
                    SidebarCaptionButton.DrawGlyph(g,0,0,size);
                    panelIcon = image.GetHicon();
                }
            }
            SendMessage(Handle,0x0080,IntPtr.Zero,enabled ? panelIcon : Icon.Handle);
            if (previous != IntPtr.Zero) DestroyIcon(previous);
            PositionCaptionButton();
        }
        protected override void OnHandleDestroyed(EventArgs e) {
            if(captionButton!=null) { captionButton.Dispose(); captionButton=null; }
            base.OnHandleDestroyed(e);
            if (panelIcon != IntPtr.Zero) { DestroyIcon(panelIcon); panelIcon = IntPtr.Zero; }
        }
        protected override void OnHandleCreated(EventArgs e) {
            base.OnHandleCreated(e);
            StyleCaption();
            if (sidebarAvailable) SetSidebarIcon(true);
        }
        string route;
        Rectangle beforeFull;
        FormWindowState beforeState;

        internal ReaderWindow(Backend service, CoreWebView2Environment environment, bool mini, Icon icon,
                              Action<string> command, Action<Exception> failed) {
            this.service = service; this.environment = environment; this.mini = mini;
            this.command = command; this.failed = failed;
            stateFile = Path.Combine(service.Data, mini ? "mini.window" : "main.window");
            Text = mini ? "拾贝 · 复习" : "拾贝 · AI 英语学习中心";
            Icon = icon;
            AutoScaleMode = AutoScaleMode.None;
            StartPosition = FormStartPosition.Manual;
            MaximizeBox = !mini;
            TopMost = mini && !service.Isolated;
            ShowInTaskbar = !mini && !service.Isolated;
            if (service.Isolated) Opacity = 0;
            browser.Dock = DockStyle.Fill;
            browser.DefaultBackgroundColor = BackColor = Color.FromArgb(247, 249, 253);
            browser.AllowExternalDrop = false;
            Controls.Add(browser);
            if (mini) InitializeMini();
        }

        int Px(int value) {
            uint dpi = IsHandleCreated ? GetDpiForWindow(Handle) : GetDpiForSystem();
            return (int)Math.Round(value * dpi / 96.0);
        }
        void Place() {
            if (mini) { PlaceMini(); placed = true; return; }
            Rectangle work = Screen.PrimaryScreen.WorkingArea;
            int w = Math.Min(work.Width, Px(1350));
            int h = Math.Min(work.Height, Px(870));
            var bounds = new Rectangle(work.Left + (work.Width-w)/2, work.Top + (work.Height-h)/2, w, h);
            try {
                if (File.Exists(stateFile)) {
                    var parts = Array.ConvertAll(File.ReadAllText(stateFile).Split(','), int.Parse);
                    if (parts.Length == 5 && parts[2] > 0 && parts[3] > 0) {
                        bounds = new Rectangle(parts[0], parts[1], parts[2], parts[3]);
                        maximize = parts[4] == 1;
                    }
                }
            } catch (IOException) {} catch (FormatException) {} catch (OverflowException) {}
            work = Screen.FromRectangle(bounds).WorkingArea;
            bounds.Width = Math.Min(work.Width, Math.Max(Px(670), bounds.Width));
            bounds.Height = Math.Min(work.Height, Math.Max(Px(450), bounds.Height));
            bounds.X = Math.Max(work.Left, Math.Min(work.Right-bounds.Width, bounds.X));
            bounds.Y = Math.Max(work.Top, Math.Min(work.Bottom-bounds.Height, bounds.Y));
            Bounds = bounds;
            UpdateMinimum();
            placed = true;
        }
        void UpdateMinimum() {
            if (!mini) MinimumSize = new Size(Px(670), Px(450));
        }
        void SaveBounds() {
            if (!placed || full || IsDisposed) return;
            var r = mini ? anchor : WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            if (r.Width <= 0 || r.Height <= 0) return;
            try {
                File.WriteAllText(stateFile, mini
                    ? String.Join(",", r.X, r.Y, r.Width, r.Height, (int)side, strip.Left, strip.Top)
                    : String.Join(",", r.X, r.Y, r.Width, r.Height, maximize ? 1 : 0));
            } catch (IOException) {} catch (UnauthorizedAccessException) {}
        }
        protected override void OnResizeEnd(EventArgs e) {
            base.OnResizeEnd(e);
            if (mini && WindowState == FormWindowState.Normal) FinishDrag();
            SaveBounds();
        }
        protected override void OnResize(EventArgs e) {
            base.OnResize(e);
            PositionCaptionButton();
            if (!placed || full) return;
            if (WindowState == FormWindowState.Minimized) {
                if (mini && Visible) BeginInvoke(new Action(Stow));
            } else if (Visible) maximize = WindowState == FormWindowState.Maximized;
        }
        protected override void OnLocationChanged(EventArgs e) {
            base.OnLocationChanged(e);
            PositionCaptionButton();
        }
        protected override void OnVisibleChanged(EventArgs e) {
            base.OnVisibleChanged(e);
            PositionCaptionButton();
        }
        protected override void OnDeactivate(EventArgs e) {
            base.OnDeactivate(e);
            if(captionButton!=null) captionButton.DismissHint();
        }
        protected override void WndProc(ref Message m) {
            if (mini) {
                if (m.Msg==0x0231) { // WM_ENTERSIZEMOVE
                    if (dockTimer.Enabled || capturePending) CancelDockAnimation();
                    dragging=true;
                }
                if (m.Msg==0x0216 && m.LParam!=IntPtr.Zero) { // WM_MOVING
                    var rect=(NativeRect)Marshal.PtrToStructure(m.LParam,typeof(NativeRect));
                    var bounded=ClampMovingCard(Rectangle.FromLTRB(rect.Left,rect.Top,rect.Right,rect.Bottom));
                    rect.Left=bounded.Left; rect.Top=bounded.Top;
                    rect.Right=bounded.Right; rect.Bottom=bounded.Bottom;
                    Marshal.StructureToPtr(rect,m.LParam,false);
                    m.Result=new IntPtr(1);
                    return;
                }
                if (dragging && m.Msg==0x0046 && m.LParam!=IntPtr.Zero) { // WM_WINDOWPOSCHANGING
                    var pos=(NativeWindowPos)Marshal.PtrToStructure(m.LParam,typeof(NativeWindowPos));
                    if ((pos.Flags&0x0002)==0) { // SWP_NOMOVE
                        bool noSize=(pos.Flags&0x0001)!=0;
                        var proposed=new Rectangle(pos.X,pos.Y,noSize?Width:pos.Cx,noSize?Height:pos.Cy);
                        var bounded=ClampMovingCard(proposed);
                        pos.X=bounded.X; pos.Y=bounded.Y;
                        if (!noSize) { pos.Cx=bounded.Width; pos.Cy=bounded.Height; }
                        Marshal.StructureToPtr(pos,m.LParam,false);
                    }
                }
            }
            // Fallback for the native caption slot while the owned button is
            // unavailable, e.g. during restoration of a minimized window.
            if (sidebarAvailable && !full && m.WParam.ToInt64()==3) {
                if (m.Msg==0x00A1 || m.Msg==0x00A3) {
                    ToggleSidebar();
                    m.Result = IntPtr.Zero;
                    return;
                }
                if(m.Msg==0x00A2) { m.Result=IntPtr.Zero; return; }
            }
            if (passive) PreventActivation(ref m);
            base.WndProc(ref m);
            if (m.Msg == 0x02E0 && m.LParam != IntPtr.Zero) { // WM_DPICHANGED
                var rect = (NativeRect)Marshal.PtrToStructure(m.LParam, typeof(NativeRect));
                UpdateMinimum();
                if (sidebarAvailable) SetSidebarIcon(true);
                var suggested=Rectangle.FromLTRB(rect.Left, rect.Top, rect.Right, rect.Bottom);
                Bounds = mini && dragging ? ClampMovingCard(suggested) : suggested;
                PositionCaptionButton();
                if (mini && placed && !dragging) LayoutMini();
            } else if (mini && placed && (m.Msg == 0x007e || m.Msg == 0x001a)) {
                BeginInvoke(new Action(LayoutMini));
            }
        }
        [StructLayout(LayoutKind.Sequential)]
        struct NativeRect { public int Left,Top,Right,Bottom; }
        [StructLayout(LayoutKind.Sequential)]
        struct NativeWindowPos {
            public IntPtr Hwnd, InsertAfter;
            public int X,Y,Cx,Cy;
            public uint Flags;
        }

        internal async void Open(string requested) {
            if (!placed) Place();
            if (mini) ShowCard(false);
            if (WindowState == FormWindowState.Minimized || maximize)
                WindowState = maximize ? FormWindowState.Maximized : FormWindowState.Normal;
            if (!Visible) Show();
            if (!service.Isolated) { Activate(); SetForegroundWindow(Handle); }
            if (!String.IsNullOrEmpty(requested)) route = requested;
            if (initializing) return;
            try {
                if (browser.CoreWebView2 == null) {
                    initializing = true;
                    await browser.EnsureCoreWebView2Async(environment);
                    if (IsDisposed) return;
                    Configure(browser.CoreWebView2);
                    initializing = false;
                } else if (String.IsNullOrEmpty(requested) || mini) {
                    if (Visible) browser.Focus();
                    return;
                }
                var core = browser.CoreWebView2;
                var url = service.Origin + "/" + (String.IsNullOrEmpty(route) ? "" : "#" + route);
                if (core.Source == url) await core.ExecuteScriptAsync("window.dispatchEvent(new HashChangeEvent('hashchange'))");
                else core.Navigate(url);
            } catch (Exception ex) { if (!IsDisposed) failed(ex); }
        }

        void Configure(CoreWebView2 core) {
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsStatusBarEnabled = false;
            if (mini) core.Settings.IsZoomControlEnabled = false;
            core.Settings.AreDevToolsEnabled = service.Isolated || Backend.Env("SHIBEI_DESKTOP_DEBUG") == "1";
            core.Settings.IsWebMessageEnabled = true;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All, CoreWebView2WebResourceRequestSourceKinds.Document);
            core.WebResourceRequested += (s,e) => {
                const string key = "X-Shibei-Session";
                if (service.Local(e.Request.Uri)) e.Request.Headers.SetHeader(key, service.Token);
                else if (e.Request.Headers.Contains(key)) e.Request.Headers.RemoveHeader(key);
            };
            core.NavigationStarting += (s,e) => {
                if (service.IsPage(e.Uri)) return;
                e.Cancel = true;
                if (e.IsUserInitiated && !e.IsRedirected) External(e.Uri);
            };
            core.NewWindowRequested += (s,e) => {
                e.Handled = true;
                if (e.IsUserInitiated && service.IsPage(core.Source)) External(e.Uri);
            };
            core.FrameNavigationStarting += (s,e) => e.Cancel = true;
            core.LaunchingExternalUriScheme += (s,e) => e.Cancel = true;
            core.WebMessageReceived += (s,e) => {
                if (!service.IsPage(e.Source) || !service.IsPage(core.Source)) return;
                string value;
                try { value = e.TryGetWebMessageAsString(); }
                catch (ArgumentException) { return; }
                if (value == null) return;
                if (!mini && (value == "sidebar:on" || value == "sidebar:off")) {
                    bool enabled = value == "sidebar:on";
                    if (enabled != sidebarAvailable) SetSidebarIcon(enabled);
                    if (enabled) core.PostWebMessageAsString("sidebar:ready");
                    return;
                }
                if (mini && value.StartsWith("mini:",StringComparison.Ordinal)) {
                    BeginInvoke(new Action<string>(MiniCommand), value);
                    return;
                }
                if (value != "main" && value != "mini" && value != "review") {
                    if (!value.StartsWith("locate:", StringComparison.Ordinal) || value.Length > 32000) return;
                    try {
                        string json = Uri.UnescapeDataString(value.Substring(7));
                        var data = new JavaScriptSerializer { RecursionLimit = 12 }.DeserializeObject(json);
                        if (!(data is Dictionary<string, object>)) return;
                        value = "locate:" + Uri.EscapeDataString(json);
                    } catch (ArgumentException) { return; } catch (InvalidOperationException) { return; }
                      catch (UriFormatException) { return; }
                }
                BeginInvoke(command, value);
            };
            core.PermissionRequested += (s,e) => {
                bool mic = !mini && Visible && service.IsPage(core.Source) && service.Local(e.Uri)
                    && e.PermissionKind == CoreWebView2PermissionKind.Microphone;
                // WebView2 displays the user's permission prompt on first use.
                e.State = mic ? CoreWebView2PermissionState.Default : CoreWebView2PermissionState.Deny;
                if (!mic) e.SavesInProfile = false;
            };
            core.ContainsFullScreenElementChanged += (s,e) => {
                if (!mini) FullScreen(core.ContainsFullScreenElement);
            };
            core.NavigationCompleted += (s,e) => { if (e.IsSuccess && Visible) browser.Focus(); };
        }
        void External(string url) {
            Uri target;
            if (!Uri.TryCreate(url, UriKind.Absolute, out target) || !String.IsNullOrEmpty(target.UserInfo) ||
                (target.Scheme != "https" && target.Scheme != "http") || service.Local(url)) return;
            try { Process.Start(new ProcessStartInfo(target.AbsoluteUri) { UseShellExecute = true }); }
            catch (System.ComponentModel.Win32Exception) { MessageBox.Show("请在 Windows 中设置默认浏览器。", "拾贝"); }
        }
        void FullScreen(bool state) {
            if (full == state) return;
            if (state) {
                full = true;
                PositionCaptionButton();
                beforeState = WindowState;
                beforeFull = beforeState == FormWindowState.Normal ? Bounds : RestoreBounds;
                var target = Screen.FromControl(this).Bounds;
                WindowState = FormWindowState.Normal;
                FormBorderStyle = FormBorderStyle.None;
                Bounds = target;
            } else {
                FormBorderStyle = FormBorderStyle.Sizable;
                Bounds = beforeFull;
                WindowState = beforeState;
                full = false;
                PositionCaptionButton();
            }
        }
        async Task Suspend() {
            try {
                var core = browser.CoreWebView2;
                if (core != null && service.IsPage(core.Source))
                    await core.ExecuteScriptAsync("document.querySelectorAll('video,audio').forEach(e=>e.pause());" +
                        "if(document.fullscreenElement)document.exitFullscreen();" +
                        "window.dispatchEvent(new Event('shibei:hide'));");
            } catch (InvalidOperationException) {} catch (COMException) {}
        }
        internal async void Stow() {
            if (mini) { tracker.Stop(); CancelDockAnimation(); strip.Hide(); }
            if (!Visible) return;
            SaveBounds();
            Hide();
            await Suspend();
        }
        protected override void OnFormClosing(FormClosingEventArgs e) {
            if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Stow(); }
            else SaveBounds();
            base.OnFormClosing(e);
        }
        internal async Task PrepareClose() {
            if (mini) CancelDockAnimation();
            SaveBounds();
            if (Visible) {
                await Task.WhenAny(Suspend(), Task.Delay(1500));
                await Task.Delay(300); // Let the final playback position reach the local service.
            }
        }
    }
}
