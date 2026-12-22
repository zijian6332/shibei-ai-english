using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Shibei {
    // The tab has no web view and never activates. The real card stays mounted when hidden.
    internal sealed class EdgeTab : Form {
        internal EdgeTab(bool isolated) {
            Text = "拾贝 · 贴边";
            FormBorderStyle = FormBorderStyle.None;
            ControlBox = false;
            MinimumSize = new Size(1,1);
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            TopMost = !isolated;
            if (isolated) Opacity = 0;
            DoubleBuffered = true;
            BackColor = Color.FromArgb(83, 108, 199);
            Cursor = Cursors.Hand;
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                var options=base.CreateParams;
                options.ExStyle |= 0x08000000 | 0x00000080; // WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                return options;
            }
        }
        protected override void WndProc(ref Message m) {
            ReaderWindow.PreventActivation(ref m);
            base.WndProc(ref m);
        }
        protected override void OnPaint(PaintEventArgs e) {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float t = Math.Min(Width, Height);
            using (var pen = new Pen(Color.FromArgb(225,234,255), t * .22f)) {
                pen.StartCap = pen.EndCap = LineCap.Round;
                if (Height > Width) g.DrawLine(pen, Width/2, Height*.34f, Width/2, Height*.66f);
                else g.DrawLine(pen, Width*.34f, Height/2, Width*.66f, Height/2);
            }
        }
    }

    internal sealed partial class ReaderWindow {
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr w, IntPtr l);
        EdgeTab strip;
        Timer tracker;
        readonly Stopwatch idle = new Stopwatch();
        Rectangle anchor;
        DockStyle side;
        bool pinned, large, dragging, passive, layoutReady, entered, typing, waitForLeave;
        protected override bool ShowWithoutActivation { get { return passive || (mini && service.Isolated); } }
        internal static void PreventActivation(ref Message m) {
            // WinForms can reapply TopMost during Show even with ShowWithoutActivation.
            if (m.Msg!=0x0046 || m.LParam==IntPtr.Zero) return; // WM_WINDOWPOSCHANGING
            int flags=IntPtr.Size*2 + 4*sizeof(int); // WINDOWPOS.flags
            Marshal.WriteInt32(m.LParam,flags,Marshal.ReadInt32(m.LParam,flags)|0x0010); // SWP_NOACTIVATE
        }

        void InitializeMini() {
            FormBorderStyle = FormBorderStyle.None;
            strip = new EdgeTab(service.Isolated);
            strip.MouseEnter += delegate { if (strip.Visible && !waitForLeave) ShowCard(true); };
            strip.MouseDown += delegate { if (strip.Visible) Open("mini"); };
            tracker = new Timer { Interval = 40 };
            tracker.Tick += delegate { TrackPointer(MousePosition); };
            Disposed += delegate { tracker.Dispose(); strip.Dispose(); };
        }
        static void Round(Form form, int radius) {
            int d = Math.Min(2*radius, Math.Min(form.Width, form.Height));
            using (var p = new GraphicsPath()) {
                p.AddArc(0,0,d,d,180,90);
                p.AddArc(form.Width-d,0,d,d,270,90);
                p.AddArc(form.Width-d,form.Height-d,d,d,0,90);
                p.AddArc(0,form.Height-d,d,d,90,90);
                p.CloseFigure();
                form.Region = new Region(p);
            }
        }
        void PlaceMini() {
            var work = Screen.PrimaryScreen.WorkingArea;
            side = DockStyle.Right;
            anchor = new Rectangle(work.Right-Px(356),work.Top+(work.Height-Px(196))/2,Px(356),Px(196));
            try {
                if (File.Exists(stateFile)) {
                    var p = Array.ConvertAll(File.ReadAllText(stateFile).Split(','),int.Parse);
                    if (p.Length==5 && p[2]>0 && p[3]>0 && p[4]>=0 && p[4]<=4) {
                        anchor = new Rectangle(p[0],p[1],p[2],p[3]);
                        side = (DockStyle)p[4];
                        if (side==DockStyle.None) side = Nearest(anchor,Screen.FromRectangle(anchor).WorkingArea);
                    }
                }
            } catch (IOException) {} catch (FormatException) {} catch (OverflowException) {}
            Bounds = anchor;
            LayoutMini();
        }
        DockStyle Nearest(Rectangle r, Rectangle work) {
            int[] gaps = { work.Left-r.Left, r.Right-work.Right, work.Top-r.Top, r.Bottom-work.Bottom };
            var edges = new [] { DockStyle.Left, DockStyle.Right, DockStyle.Top, DockStyle.Bottom };
            // Count overhang as a hit, so dragging past a screen boundary still docks.
            int best = -Px(8)-1;
            DockStyle result = DockStyle.None;
            for (int i=0; i<4; i++) {
                if (gaps[i]>best) { best = gaps[i]; result = edges[i]; }
            }
            return result;
        }
        Rectangle Fit(Rectangle center, Rectangle work, int width, int height) {
            int w=Math.Min(work.Width,Px(width)), h=Math.Min(work.Height,Px(height));
            int x=center.X+(center.Width-w)/2, y=center.Y+(center.Height-h)/2;
            if (side==DockStyle.Left) x=work.Left;
            if (side==DockStyle.Right) x=work.Right-w;
            if (side==DockStyle.Top) y=work.Top;
            if (side==DockStyle.Bottom) y=work.Bottom-h;
            return new Rectangle(Math.Max(work.Left,Math.Min(work.Right-w,x)),
                                 Math.Max(work.Top,Math.Min(work.Bottom-h,y)),w,h);
        }
        void LayoutMini() {
            if (IsDisposed || dragging) return;
            var work=Screen.FromRectangle(anchor).WorkingArea;
            anchor=Fit(anchor,work,356,196);
            Bounds=large ? Fit(anchor,work,520,430) : anchor;
            Round(this,Px(15));
            bool vertical=side==DockStyle.Left || side==DockStyle.Right;
            var tab=Fit(anchor,work,vertical?10:64,vertical?64:10);
            strip.MaximumSize=tab.Size;
            strip.Bounds=tab;
            Round(strip,Px(5));
        }
        void FinishDrag() {
            side=Nearest(Bounds,Screen.FromRectangle(Bounds).WorkingArea);
            anchor=Bounds;
            dragging=false;
            typing=false;
            LayoutMini();
            entered=true;
            idle.Restart();
        }
        void TrackPointer(Point pt) {
            if (dragging || MouseButtons!=MouseButtons.None) { idle.Restart(); return; }
            if (strip.Visible) {
                if (!strip.Bounds.Contains(pt)) waitForLeave=false;
                else if (!waitForLeave) ShowCard(true);
                return;
            }
            if (!Visible || !layoutReady || pinned || side==DockStyle.None) return;
            if (Bounds.Contains(pt)) { entered=true; typing=false; idle.Restart(); return; }
            if (typing && ContainsFocus) { idle.Restart(); return; }
            if (idle.ElapsedMilliseconds >= (entered?180:3000)) Retract();
        }
        void ShowCard(bool hover) {
            strip.Hide();
            passive=hover;
            try {
                if (hover) Enabled=false;
                if (!Visible) Show();
            } finally {
                if (hover) Enabled=true;
                passive=false;
            }
            typing=false;
            entered=hover || Bounds.Contains(MousePosition);
            idle.Restart();
            tracker.Start();
        }
        internal void Retract() {
            if (side==DockStyle.None || pinned || !layoutReady) { Stow(); return; }
            SaveBounds();
            waitForLeave=strip.Bounds.Contains(MousePosition);
            var previous=GetForegroundWindow();
            Hide();
            // A modeless Form.Show may select even a no-activate tool window
            // when the reader is active on this same UI thread.
            strip.Enabled=false;
            try { strip.Show(); } finally { strip.Enabled=true; }
            if (previous!=IntPtr.Zero && previous!=Handle && GetForegroundWindow()==strip.Handle)
                SetForegroundWindow(previous);
        }
        void MiniCommand(string msg) {
            if (msg=="mini:close") { Stow(); return; }
            if (msg=="mini:fold") { Retract(); return; }
            if (msg=="mini:key") { typing=true; idle.Restart(); return; }
            if (msg=="mini:drag" && Visible && MouseButtons==MouseButtons.Left) {
                dragging=true;
                Point cursor=MousePosition;
                ReleaseCapture();
                SendMessage(Handle,0x00A1,new IntPtr(2),new IntPtr((cursor.Y<<16)|(cursor.X&0xffff)));
                if (dragging) { FinishDrag(); SaveBounds(); }
                return;
            }
            if (msg!="mini:compact" && msg!="mini:large" && msg!="mini:compact:pin" && msg!="mini:large:pin") return;
            bool grow=msg.StartsWith("mini:large",StringComparison.Ordinal);
            pinned=msg.EndsWith(":pin",StringComparison.Ordinal);
            if (!layoutReady || grow!=large) { large=grow; LayoutMini(); }
            layoutReady=true;
            idle.Restart();
        }
    }
}
