using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Shibei {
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
            if (!placed || full) return;
            if (WindowState == FormWindowState.Minimized) {
                if (mini && Visible) BeginInvoke(new Action(Stow));
            } else if (Visible) maximize = WindowState == FormWindowState.Maximized;
        }
        protected override void WndProc(ref Message m) {
            if (passive) PreventActivation(ref m);
            base.WndProc(ref m);
            if (m.Msg == 0x02E0 && m.LParam != IntPtr.Zero) { // WM_DPICHANGED
                var rect = (NativeRect)Marshal.PtrToStructure(m.LParam, typeof(NativeRect));
                UpdateMinimum();
                Bounds = Rectangle.FromLTRB(rect.Left, rect.Top, rect.Right, rect.Bottom);
                if (mini && placed && !dragging) LayoutMini();
            } else if (mini && placed && (m.Msg == 0x007e || m.Msg == 0x001a)) {
                BeginInvoke(new Action(LayoutMini));
            }
        }
        [StructLayout(LayoutKind.Sequential)]
        struct NativeRect { public int Left,Top,Right,Bottom; }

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
            if (mini) { tracker.Stop(); strip.Hide(); }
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
            SaveBounds();
            if (Visible) {
                await Task.WhenAny(Suspend(), Task.Delay(1500));
                await Task.Delay(300); // Let the final playback position reach the local service.
            }
        }
    }
}
