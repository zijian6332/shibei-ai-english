using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

[assembly: AssemblyTitle("拾贝")]
[assembly: AssemblyProduct("拾贝 · AI 英语学习中心")]
[assembly: AssemblyVersion("0.3.0.0")]
[assembly: AssemblyFileVersion("0.3.0.0")]

namespace Shibei {
    internal static class Program {
        [STAThread]
        static int Main(string[] args) {
            int port;
            if (!int.TryParse(Backend.Env("STUDY_DESK_PORT") ?? "18764", out port) || port < 1024 || port > 65535)
                return 2;
            var command = args.Length == 0 ? "main" : args[0].TrimStart('-');
            if (Array.IndexOf(Shell.Commands, command) < 0) return 2;
            string group = @"Local\Shibei.Desktop." + WindowsIdentity.GetCurrent().User.Value + "." + port;
            bool first;
            using (var mutex = new Mutex(true, group, out first)) {
                if (!first) {
                    for (int i = 0; i < 40; i++) {
                        try {
                            using (var signal = EventWaitHandle.OpenExisting(group + "." + command)) signal.Set();
                            return 0;
                        } catch (WaitHandleCannotBeOpenedException) { Thread.Sleep(50); }
                    }
                    return 3;
                }
                if (command == "exit") return 0;
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                try {
                    using (var service = new Backend(port))
                    using (var shell = new Shell(service, group, command)) Application.Run(shell);
                    return Environment.ExitCode;
                } catch (Exception ex) { Report(ex); return 1; }
            }
        }
        internal static void Report(Exception ex) {
            var folder = Backend.Env("SHIBEI_DESKTOP_DATA_DIR");
            if ((Backend.Env("SHIBEI_DESKTOP_NO_START") == "1" || Backend.Env("SHIBEI_DESKTOP_TEST_HIDDEN") == "1")
                && !String.IsNullOrEmpty(folder))
                File.WriteAllText(Path.Combine(folder, "desktop-error.log"), ex.ToString());
            else
                MessageBox.Show(ex.Message, "拾贝启动失败", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    // An invisible native handle keeps tray commands and hotkeys alive while both windows are hidden.
    internal sealed class CommandSink : Control {
        [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr hwnd, int id, uint mods, uint vk);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr hwnd, int id);
        internal Action<string> InvokeCommand;
        internal bool Bind(int id, Keys key) {
            return RegisterHotKey(Handle, id, 0x4003 /* no repeat, Alt+Ctrl */, (uint)key);
        }
        protected override void WndProc(ref Message m) {
            if (m.Msg == 0x0312) InvokeCommand(m.WParam.ToInt32() == 1 ? "main" : "toggle");
            else base.WndProc(ref m);
        }
        protected override void OnHandleDestroyed(EventArgs e) {
            UnregisterHotKey(Handle, 1); UnregisterHotKey(Handle, 2);
            base.OnHandleDestroyed(e);
        }
    }

    internal sealed class Shell : ApplicationContext {
        internal static readonly string[] Commands = { "main", "mini", "review", "exit" };
        readonly EventWaitHandle[] events = new EventWaitHandle[Commands.Length];
        readonly RegisteredWaitHandle[] waits = new RegisteredWaitHandle[Commands.Length];
        readonly CommandSink sink = new CommandSink();
        readonly NotifyIcon tray;
        readonly ContextMenuStrip menu = new ContextMenuStrip();
        readonly Backend service;
        readonly Icon appIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ReaderWindow main, mini;
        readonly List<string> pending = new List<string>();
        bool ready, closing;

        internal Shell(Backend service, string group, string first) {
            this.service = service;
            pending.Add(first);
            sink.InvokeCommand = Dispatch;
            sink.CreateControl();
            for (int i = 0; i < Commands.Length; i++) {
                var name = Commands[i];
                events[i] = new EventWaitHandle(false, EventResetMode.AutoReset, group + "." + name);
                waits[i] = ThreadPool.RegisterWaitForSingleObject(events[i], delegate {
                    try { sink.BeginInvoke(new Action<string>(Dispatch), name); }
                    catch (InvalidOperationException) { /* Window has already closed. */ }
                }, null, Timeout.Infinite, false);
            }
            bool mainKey = !service.Isolated && sink.Bind(1, Keys.B);
            bool miniKey = !service.Isolated && sink.Bind(2, Keys.R);
            menu.Items.Add("打开拾贝" + (mainKey ? "     Ctrl+Alt+B" : ""), null, delegate { Dispatch("main"); });
            menu.Items.Add("展开或收起刷词小窗" + (miniKey ? "     Ctrl+Alt+R" : ""), null, delegate { Dispatch("toggle"); });
            menu.Items.Add("进入复习", null, delegate { Dispatch("review"); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("退出拾贝", null, delegate { Dispatch("exit"); });
            tray = new NotifyIcon { Icon = appIcon, Text = "拾贝 · AI 英语学习中心", ContextMenuStrip = menu, Visible = !service.Isolated };
            tray.MouseClick += delegate(object sender, MouseEventArgs e) {
                if (e.Button == MouseButtons.Left) Dispatch("main");
            };
            Application.Idle += Start;
        }

        async void Start(object sender, EventArgs e) {
            Application.Idle -= Start;
            try {
                await Task.Run((Action)service.Start);
                if (pending.Contains("exit")) { ExitThread(); return; }
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(service.Data, "WebView"));
                if (pending.Contains("exit")) { ExitThread(); return; }
                main = new ReaderWindow(service, env, false, appIcon, Dispatch, Failure);
                mini = new ReaderWindow(service, env, true, appIcon, Dispatch, Failure);
                ready = true;
                foreach (var request in pending) Dispatch(request);
                pending.Clear();
            } catch (Exception ex) { Failure(ex); }
        }
        void Failure(Exception ex) {
            if (closing) return;
            closing = true;
            Environment.ExitCode = 1;
            Program.Report(ex);
            ExitThread();
        }
        void Dispatch(string command) {
            if (closing) return;
            if (!ready) {
                // Keep the most recent request for each window while the service boots.
                if (pending.Contains("exit")) return;
                if (command == "toggle") command = "mini";
                pending.RemoveAll(p => (p == "mini") == (command == "mini"));
                pending.Add(command);
                return;
            }
            if (command == "exit") { Quit(); return; }
            if (command == "toggle" && mini.Visible) { mini.Retract(); return; }
            if (command == "mini" || command == "toggle") {
                mini.Open("mini");
            } else {
                main.Open(command == "main" ? "" : command);
            }
        }
        async void Quit() {
            closing = true;
            await Task.WhenAll(main.PrepareClose(), mini.PrepareClose());
            ExitThread();
        }
        protected override void Dispose(bool disposing) {
            if (disposing) {
                closing = true;
                Application.Idle -= Start;
                for (int i = 0; i < waits.Length; i++) {
                    waits[i].Unregister(null);
                    events[i].Dispose();
                }
                tray.Visible = false;
                tray.Dispose(); menu.Dispose(); sink.Dispose();
                if (main != null) main.Dispose();
                if (mini != null) mini.Dispose();
                appIcon.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
