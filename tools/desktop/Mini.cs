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
        readonly Bitmap logo;
        internal bool Held;
        internal EdgeTab(bool isolated, Icon icon) {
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
            BackColor = Color.FromArgb(53,94,209);
            Cursor = Cursors.Hand;
            var path=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,@"..\..\desk\static\shibei.ico"));
            // Decode the PNG-compressed ICO through Windows. Framework Icon.ToBitmap
            // assumes a BMP frame for some icon sizes when loaded directly from disk.
            try {
                if (File.Exists(path)) {
                    using (var artwork=new Icon(path,128,128))
                    using (var handle=Icon.FromHandle(artwork.Handle)) logo=handle.ToBitmap();
                }
            } catch (ArgumentException) {} catch (IOException) {}
            if (logo==null) logo=icon.ToBitmap();
        }
        protected override void Dispose(bool disposing) {
            if (disposing && logo!=null) logo.Dispose();
            base.Dispose(disposing);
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
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.DrawImage(logo,ClientRectangle);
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
        bool pinned, dragging, passive, layoutReady, entered, typing, waitForLeave, moved, floatingShell;
        Point grab, initial;
        readonly Stopwatch hoverTime = new Stopwatch();
        const int TileSize=44;
        protected override bool ShowWithoutActivation { get { return passive || (mini && service.Isolated); } }
        internal static void PreventActivation(ref Message m) {
            // WinForms can reapply TopMost during Show even with ShowWithoutActivation.
            if (m.Msg!=0x0046 || m.LParam==IntPtr.Zero) return; // WM_WINDOWPOSCHANGING
            int flags=IntPtr.Size*2 + 4*sizeof(int); // WINDOWPOS.flags
            Marshal.WriteInt32(m.LParam,flags,Marshal.ReadInt32(m.LParam,flags)|0x0010); // SWP_NOACTIVATE
        }

        void InitializeMini() {
            FormBorderStyle = FormBorderStyle.None;
            strip = new EdgeTab(service.Isolated, Icon);
            strip.MouseHover += delegate {
                if (strip.Visible && !strip.Held && !waitForLeave && MouseButtons==MouseButtons.None) ShowCard(true);
            };
            strip.MouseDown += delegate(object sender, MouseEventArgs e) {
                if (e.Button!=MouseButtons.Left) return;
                grab=e.Location; initial=strip.Location;
                strip.Held=true; moved=false; strip.Capture=true;
                hoverTime.Reset();
            };
            strip.MouseMove += delegate(object sender, MouseEventArgs e) {
                if (!strip.Held) return;
                var pt=strip.PointToScreen(e.Location);
                pt.Offset(-grab.X,-grab.Y);
                if (!moved && Math.Abs(pt.X-initial.X)<Px(4) && Math.Abs(pt.Y-initial.Y)<Px(4)) return;
                moved=true;
                strip.Cursor=Cursors.SizeAll;
                strip.Location=pt;
            };
            strip.MouseUp += delegate(object sender, MouseEventArgs e) {
                if (!strip.Held || e.Button!=MouseButtons.Left) return;
                EndTileDrag();
                if (!moved) Open("mini");
            };
            strip.MouseCaptureChanged += delegate {
                if (strip.Held && !strip.Capture) BeginInvoke(new Action(EndTileDrag));
            };
            tracker = new Timer { Interval = 40 };
            tracker.Tick += delegate { TrackPointer(MousePosition); };
            Disposed += delegate { tracker.Dispose(); strip.Dispose(); };
        }
        void EndTileDrag() {
            if (!strip.Held) return;
            strip.Held=false;
            strip.Capture=false;
            strip.Cursor=Cursors.Hand;
            if (!moved) return;
            var tile=strip.Bounds;
            side=Nearest(tile,Screen.FromRectangle(tile).WorkingArea);
            floatingShell=side==DockStyle.None;
            waitForLeave=true;
            LayoutMini(tile);
            SaveBounds();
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
            Rectangle tile=Rectangle.Empty;
            side = DockStyle.Right;
            anchor = new Rectangle(work.Right-Px(356),work.Top+(work.Height-Px(196))/2,Px(356),Px(196));
            try {
                if (File.Exists(stateFile)) {
                    var p = Array.ConvertAll(File.ReadAllText(stateFile).Split(','),int.Parse);
                    if ((p.Length==5 || p.Length==7) && p[2]>0 && p[3]>0 && p[4]>=0 && p[4]<=4) {
                        anchor = new Rectangle(p[0],p[1],p[2],p[3]);
                        side = (DockStyle)p[4];
                        if (p.Length==7) {
                            tile=new Rectangle(p[5],p[6],Px(TileSize),Px(TileSize));
                            floatingShell=side==DockStyle.None;
                        } else if (side==DockStyle.None) side = Nearest(anchor,Screen.FromRectangle(anchor).WorkingArea);
                    }
                }
            } catch (IOException) {} catch (FormatException) {} catch (OverflowException) {}
            Bounds = anchor;
            LayoutMini(tile.IsEmpty?anchor:tile);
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
            LayoutMini(placed?strip.Bounds:anchor);
        }
        void LayoutMini(Rectangle center) {
            if (IsDisposed || dragging || strip.Held) return;
            var work=Screen.FromRectangle(center).WorkingArea;
            var tab=Fit(center,work,TileSize,TileSize);
            anchor=Fit(tab,work,356,196);
            Bounds=anchor;
            Round(this,Px(15));
            strip.MaximumSize=tab.Size;
            strip.Bounds=tab;
            Round(strip,Px(11));
        }
        void FinishDrag() {
            side=Nearest(Bounds,Screen.FromRectangle(Bounds).WorkingArea);
            anchor=Bounds;
            dragging=false;
            typing=false;
            floatingShell=false;
            LayoutMini(anchor);
            entered=true;
            idle.Restart();
        }
        void TrackPointer(Point pt) {
            if (dragging || strip.Held || MouseButtons!=MouseButtons.None) { idle.Restart(); hoverTime.Reset(); return; }
            if (strip.Visible) {
                if (!strip.Bounds.Contains(pt)) { waitForLeave=false; hoverTime.Reset(); }
                else if (!waitForLeave) {
                    if (!hoverTime.IsRunning) hoverTime.Start();
                    if (hoverTime.ElapsedMilliseconds>=320) ShowCard(true);
                }
                return;
            }
            if (!Visible || !layoutReady || pinned || (side==DockStyle.None && !floatingShell)) return;
            if (Bounds.Contains(pt)) { entered=true; typing=false; idle.Restart(); return; }
            if (typing && ContainsFocus) { idle.Restart(); return; }
            if (idle.ElapsedMilliseconds >= (entered?180:3000)) Retract();
        }
        void ShowCard(bool hover) {
            hoverTime.Reset();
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
            if (!layoutReady) { Stow(); return; }
            if (side==DockStyle.None) floatingShell=true;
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
            if (msg!="mini:compact" && msg!="mini:compact:pin") return;
            pinned=msg.EndsWith(":pin",StringComparison.Ordinal);
            if (!layoutReady) LayoutMini();
            layoutReady=true;
            idle.Restart();
        }
    }
}
