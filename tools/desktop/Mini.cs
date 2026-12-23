using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

namespace Shibei {
    // Like VocabApp's pixmap overlay, this paints the entire captured card
    // into the current animation rectangle, while the live page stays mounted.
    internal sealed class DockSnapshotOverlay : Control {
        Bitmap snapshot;
        Rectangle destination;
        internal bool HasSnapshot { get { return snapshot!=null; } }

        internal DockSnapshotOverlay() {
            Text="拾贝 · 动画画面";
            Dock=DockStyle.Fill;
            TabStop=false;
            Enabled=false;
            BackColor=ColorTranslator.FromHtml("#f3f6fa");
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.Opaque,true);
            Hide();
        }
        internal void Replace(Bitmap image) {
            var previous=snapshot;
            snapshot=image;
            if (previous!=null) previous.Dispose();
        }
        internal void Present(Rectangle rect) {
            destination=rect;
            if (!Visible) { Show(); BringToFront(); }
            Invalidate();
        }
        protected override void OnPaint(PaintEventArgs e) {
            e.Graphics.Clear(BackColor);
            if (snapshot==null || destination.IsEmpty) return;
            e.Graphics.InterpolationMode=InterpolationMode.HighQualityBicubic;
            e.Graphics.PixelOffsetMode=PixelOffsetMode.HighQuality;
            e.Graphics.DrawImage(snapshot,destination,0,0,snapshot.Width,snapshot.Height,GraphicsUnit.Pixel);
        }
        protected override void Dispose(bool disposing) {
            if (disposing && snapshot!=null) { snapshot.Dispose(); snapshot=null; }
            base.Dispose(disposing);
        }
    }

    // The tab has no web view and never activates. The real card stays mounted when hidden.
    internal sealed class EdgeTab : Form {
        DockStyle edge = DockStyle.Right;
        internal bool Held;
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
            BackColor = ColorTranslator.FromHtml("#dce5f0");
            Cursor = Cursors.Hand;
        }
        internal void SetEdge(DockStyle value) {
            edge=value;
            Invalidate();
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
            // Light-theme capsule and inward-facing handle from VocabApp 1.5.3.
            float scale=Math.Min(ClientSize.Width,ClientSize.Height)/10f;
            if (scale<=0) return;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.ScaleTransform(scale,scale);
            float w=ClientSize.Width/scale, h=ClientSize.Height/scale;
            float cx=w/2, cy=h/2, diameter= Math.Min(8,Math.Min(w-2,h-2));
            if (diameter<=0) return;
            using (var capsule=new GraphicsPath())
            using (var border=new Pen(ColorTranslator.FromHtml("#9baec5"),1f))
            using (var grip=new Pen(ColorTranslator.FromHtml("#415977"),1.2f)) {
                capsule.AddArc(1,1,diameter,diameter,180,90);
                capsule.AddArc(w-1-diameter,1,diameter,diameter,270,90);
                capsule.AddArc(w-1-diameter,h-1-diameter,diameter,diameter,0,90);
                capsule.AddArc(1,h-1-diameter,diameter,diameter,90,90);
                capsule.CloseFigure();
                g.DrawPath(border,capsule);
                grip.StartCap=grip.EndCap=LineCap.Round;
                bool vertical=edge==DockStyle.Left || edge==DockStyle.Right;
                foreach (float offset in new float[]{-12,0,12})
                    g.DrawEllipse(grip,cx+(vertical?0:offset)-1.1f,cy+(vertical?offset:0)-1.1f,2.2f,2.2f);
                float sign=edge==DockStyle.Left || edge==DockStyle.Top?1f:-1f;
                if (vertical)
                    g.DrawLines(grip,new[]{new PointF(cx+sign,cy-3.2f),new PointF(cx+sign*3.4f,cy),new PointF(cx+sign,cy+3.2f)});
                else
                    g.DrawLines(grip,new[]{new PointF(cx-3.2f,cy+sign),new PointF(cx,cy+sign*3.4f),new PointF(cx+3.2f,cy+sign)});
            }
        }
    }

    internal sealed partial class ReaderWindow {
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr w, IntPtr l);
        EdgeTab strip;
        DockSnapshotOverlay dockOverlay;
        Timer tracker, dockTimer;
        readonly Stopwatch idle = new Stopwatch();
        readonly Stopwatch dockClock = new Stopwatch();
        double dockAmount=1, dockFrom, dockTarget=1;
        int dockDuration;
        int captureGeneration;
        bool reverseOnHover, capturePending;
        Rectangle dockVisibleBounds;
        Rectangle anchor;
        DockStyle side;
        bool pinned, dragging, mouseDragging, passive, layoutReady, entered, typing, waitForLeave, moved;
        Point grab, initial;
        const int StripThickness=10, StripLength=64, DockAnimationMs=140;
        internal bool MiniWantsOpen { get { return Visible && !capturePending && (!dockTimer.Enabled || dockTarget==1); } }
        protected override bool ShowWithoutActivation { get { return passive || (mini && service.Isolated); } }
        internal static void PreventActivation(ref Message m) {
            // WinForms can reapply TopMost during Show even with ShowWithoutActivation.
            if (m.Msg!=0x0046 || m.LParam==IntPtr.Zero) return; // WM_WINDOWPOSCHANGING
            int flags=IntPtr.Size*2 + 4*sizeof(int); // WINDOWPOS.flags
            Marshal.WriteInt32(m.LParam,flags,Marshal.ReadInt32(m.LParam,flags)|0x0010); // SWP_NOACTIVATE
        }

        void InitializeMini() {
            FormBorderStyle = FormBorderStyle.None;
            dockOverlay=new DockSnapshotOverlay();
            Controls.Add(dockOverlay);
            strip = new EdgeTab(service.Isolated);
            EventHandler reveal=delegate {
                if (strip.Visible && !strip.Held && !waitForLeave && MouseButtons==MouseButtons.None) ShowCard(true);
            };
            strip.MouseEnter += reveal;
            strip.MouseHover += reveal;
            strip.MouseDown += delegate(object sender, MouseEventArgs e) {
                if (e.Button!=MouseButtons.Left) return;
                grab=e.Location; initial=strip.Location;
                strip.Held=true; moved=false; strip.Capture=true;
            };
            strip.MouseMove += delegate(object sender, MouseEventArgs e) {
                if (!strip.Held) return;
                var pointer=strip.PointToScreen(e.Location);
                var pt=pointer;
                pt.Offset(-grab.X,-grab.Y);
                if (!moved && Math.Abs(pt.X-initial.X)<Px(4) && Math.Abs(pt.Y-initial.Y)<Px(4)) return;
                moved=true;
                strip.Cursor=Cursors.SizeAll;
                strip.Location=ClampToWorkArea(new Rectangle(pt,strip.Size),Screen.FromPoint(pointer).WorkingArea).Location;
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
            dockTimer = new Timer { Interval = 15 };
            dockTimer.Tick += delegate { AnimateDock(); };
            Disposed += delegate { tracker.Dispose(); dockTimer.Dispose(); strip.Dispose(); };
        }
        void EndTileDrag() {
            if (!strip.Held) return;
            strip.Held=false;
            strip.Capture=false;
            strip.Cursor=Cursors.Hand;
            if (!moved) return;
            var tab=strip.Bounds;
            side=Nearest(tab,Screen.FromRectangle(tab).WorkingArea,false);
            anchor=tab;
            waitForLeave=true;
            LayoutMini();
            SaveBounds();
        }
        static void Round(Form form, int radius) {
            RoundArea(form,new Rectangle(Point.Empty,form.Size),radius);
        }
        static void RoundArea(Form form, Rectangle area, int radius) {
            int d = Math.Max(1,Math.Min(2*radius, Math.Min(area.Width,area.Height)));
            using (var p = new GraphicsPath()) {
                p.AddArc(area.Left,area.Top,d,d,180,90);
                p.AddArc(area.Right-d,area.Top,d,d,270,90);
                p.AddArc(area.Right-d,area.Bottom-d,d,d,0,90);
                p.AddArc(area.Left,area.Bottom-d,d,d,90,90);
                p.CloseFigure();
                var previous=form.Region;
                form.Region = new Region(p);
                if (previous!=null) previous.Dispose();
            }
        }
        void PlaceMini() {
            var work = Screen.PrimaryScreen.WorkingArea;
            side = DockStyle.Right;
            anchor = new Rectangle(work.Right-Px(356),work.Top+(work.Height-Px(196))/2,Px(356),Px(196));
            try {
                if (File.Exists(stateFile)) {
                    var p = Array.ConvertAll(File.ReadAllText(stateFile).Split(','),int.Parse);
                    if ((p.Length==5 || p.Length==7) && p[2]>0 && p[3]>0 && p[4]>=0 && p[4]<=4) {
                        anchor = new Rectangle(p[0],p[1],p[2],p[3]);
                        side = (DockStyle)p[4];
                        // Previous versions saved seven fields, including the old
                        // square shell's position. The expanded anchor is authoritative.
                        if (side==DockStyle.None) side = Nearest(anchor,Screen.FromRectangle(anchor).WorkingArea);
                    }
                }
            } catch (IOException) {} catch (FormatException) {} catch (OverflowException) {}
            LayoutMini();
        }
        DockStyle Nearest(Rectangle r, Rectangle work, bool requireSnap=true) {
            int[] gaps = { work.Left-r.Left, r.Right-work.Right, work.Top-r.Top, r.Bottom-work.Bottom };
            var edges = new [] { DockStyle.Left, DockStyle.Right, DockStyle.Top, DockStyle.Bottom };
            // Count overhang as a hit, so dragging past a screen boundary still docks.
            int best = requireSnap ? -Px(8)-1 : Int32.MinValue;
            DockStyle result = DockStyle.None;
            for (int i=0; i<4; i++) {
                if (gaps[i]>best) { best = gaps[i]; result = edges[i]; }
            }
            return result;
        }
        static Rectangle ClampToWorkArea(Rectangle rect, Rectangle work) {
            int w=Math.Min(work.Width,rect.Width), h=Math.Min(work.Height,rect.Height);
            return new Rectangle(
                Math.Max(work.Left,Math.Min(work.Right-w,rect.X)),
                Math.Max(work.Top,Math.Min(work.Bottom-h,rect.Y)),w,h);
        }
        Rectangle ClampMovingCard(Rectangle rect) {
            var screen=mouseDragging?Screen.FromPoint(MousePosition):Screen.FromRectangle(rect);
            return ClampToWorkArea(rect,screen.WorkingArea);
        }
        Rectangle Fit(Rectangle center, Rectangle work, int width, int height) {
            int w=Math.Min(work.Width,Px(width)), h=Math.Min(work.Height,Px(height));
            int x=center.X+(center.Width-w)/2, y=center.Y+(center.Height-h)/2;
            if (side==DockStyle.Left) x=work.Left;
            if (side==DockStyle.Right) x=work.Right-w;
            if (side==DockStyle.Top) y=work.Top;
            if (side==DockStyle.Bottom) y=work.Bottom-h;
            return ClampToWorkArea(new Rectangle(x,y,w,h),work);
        }
        void LayoutMini() {
            if (IsDisposed || dragging || strip.Held) return;
            var work=Screen.FromRectangle(anchor).WorkingArea;
            anchor=Fit(anchor,work,356,196);
            Bounds=anchor;
            bool horizontal=side==DockStyle.Top || side==DockStyle.Bottom;
            var tab=Fit(anchor,work,horizontal?StripLength:StripThickness,horizontal?StripThickness:StripLength);
            // Remove the old orientation's maximum before rotating the strip.
            strip.MaximumSize=Size.Empty;
            strip.MaximumSize=tab.Size;
            strip.Bounds=tab;
            strip.SetEdge(side==DockStyle.None?DockStyle.Right:side);
            Round(strip,Px(4));
            if (dockTimer.Enabled) ApplyDockClip(dockAmount);
            else Round(this,Px(18));
        }
        void FinishDrag() {
            var work=Screen.FromRectangle(Bounds).WorkingArea;
            anchor=ClampToWorkArea(Bounds,work);
            side=Nearest(anchor,work);
            dragging=false;
            mouseDragging=false;
            typing=false;
            LayoutMini();
            entered=true;
            idle.Restart();
        }
        void TrackPointer(Point pt) {
            if (dragging || strip.Held || MouseButtons!=MouseButtons.None) { idle.Restart(); return; }
            if (capturePending) {
                if (reverseOnHover && Bounds.Contains(pt)) { CancelCapture(); idle.Restart(); }
                return;
            }
            if (dockTimer.Enabled) {
                if (dockTarget==0 && reverseOnHover &&
                    (dockVisibleBounds.Contains(pt) || strip.Bounds.Contains(pt))) ShowCard(true);
                return;
            }
            if (strip.Visible) {
                if (!strip.Bounds.Contains(pt)) waitForLeave=false;
                else if (!waitForLeave) ShowCard(true);
                return;
            }
            if (!Visible || !layoutReady || pinned || side==DockStyle.None) return;
            if (Bounds.Contains(pt)) { entered=true; typing=false; idle.Restart(); return; }
            if (typing && ContainsFocus) { idle.Restart(); return; }
            if (idle.ElapsedMilliseconds >= (entered?180:3000)) Retract(true);
        }
        static int Interpolate(int start,int end,double t) {
            return (int)Math.Round(start+(end-start)*t);
        }
        void ApplyDockClip(double amount) {
            dockAmount=amount;
            var from=strip.Bounds;
            var to=Bounds;
            dockVisibleBounds=Rectangle.FromLTRB(
                Interpolate(from.Left,to.Left,amount),Interpolate(from.Top,to.Top,amount),
                Interpolate(from.Right,to.Right,amount),Interpolate(from.Bottom,to.Bottom,amount));
            var local=dockVisibleBounds;
            local.Offset(-to.Left,-to.Top);
            if (dockOverlay.HasSnapshot) dockOverlay.Present(local);
            RoundArea(this,local,Interpolate(Px(4),Px(18),amount));
            if (dockOverlay.Visible) dockOverlay.Update();
        }
        void StartDockAnimation(double target) {
            dockFrom=dockAmount;
            dockTarget=target;
            dockDuration=Math.Max(1,(int)Math.Round(DockAnimationMs*Math.Abs(target-dockFrom)));
            ApplyDockClip(dockFrom);
            dockClock.Restart();
            dockTimer.Start();
        }
        void AnimateDock() {
            double t=Math.Min(1,dockClock.Elapsed.TotalMilliseconds/dockDuration);
            double eased=1-Math.Pow(1-t,3); // VocabApp's OutCubic easing
            ApplyDockClip(dockFrom+(dockTarget-dockFrom)*eased);
            if (t<1) return;
            dockTimer.Stop();
            if (dockTarget==0) {
                if (!reverseOnHover) waitForLeave=strip.Bounds.Contains(MousePosition);
                FinishRetraction();
            }
            else { dockOverlay.Hide(); idle.Restart(); }
            reverseOnHover=false;
        }
        void CancelCapture() {
            ++captureGeneration;
            capturePending=false;
        }
        void CancelDockAnimation() {
            CancelCapture();
            dockTimer.Stop();
            dockClock.Reset();
            dockAmount=dockTarget=1;
            reverseOnHover=false;
            dockOverlay.Hide();
            if (placed && Width>0 && Height>0) Round(this,Px(18));
        }
        void ShowCard(bool hover) {
            if (capturePending) CancelCapture();
            bool fromStrip=strip.Visible;
            bool reversing=dockTimer.Enabled && dockTarget==0;
            bool animate=(fromStrip || reversing) && dockOverlay.HasSnapshot;
            if (fromStrip && animate) {
                dockTimer.Stop();
                ApplyDockClip(0);
            } else if (fromStrip) {
                CancelDockAnimation();
            }
            passive=hover;
            try {
                if (hover) Enabled=false;
                if (!Visible) Show();
            } finally {
                if (hover) Enabled=true;
                passive=false;
            }
            strip.Hide();
            if (animate) StartDockAnimation(1);
            typing=false;
            entered=hover || Bounds.Contains(MousePosition);
            idle.Restart();
            tracker.Start();
        }
        internal void Retract(bool automatic=false) {
            if (!Visible || capturePending || (dockTimer.Enabled && dockTarget==0)) return;
            if (!layoutReady) { Stow(); return; }
            if (side==DockStyle.None) {
                side=Nearest(anchor,Screen.FromRectangle(anchor).WorkingArea,false);
                LayoutMini();
            }
            SaveBounds();
            waitForLeave=strip.Bounds.Contains(MousePosition);
            reverseOnHover=automatic && !waitForLeave;
            if (dockTimer.Enabled) StartDockAnimation(0);
            else CaptureThenRetract(automatic);
        }
        async void CaptureThenRetract(bool automatic) {
            int generation=++captureGeneration;
            capturePending=true;
            Bitmap image=null;
            try {
                var core=browser.CoreWebView2;
                if (core!=null) {
                    using (var stream=new MemoryStream()) {
                        await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream);
                        stream.Position=0;
                        using (var decoded=Image.FromStream(stream)) image=new Bitmap(decoded);
                    }
                }
            } catch (InvalidOperationException) {} catch (COMException) {} catch (ArgumentException) {}
            if (IsDisposed || generation!=captureGeneration) {
                if (image!=null) image.Dispose();
                return;
            }
            capturePending=false;
            if (!Visible || dragging || (automatic && (pinned || Bounds.Contains(MousePosition)))) {
                if (image!=null) image.Dispose();
                idle.Restart();
                return;
            }
            if (image!=null) {
                dockOverlay.Replace(image);
                StartDockAnimation(0);
            } else {
                // If the renderer is unavailable, never animate stale card content.
                dockOverlay.Replace(null);
                dockOverlay.Hide();
                dockAmount=dockTarget=0;
                FinishRetraction();
            }
        }
        void FinishRetraction() {
            var previous=GetForegroundWindow();
            Hide();
            dockOverlay.Hide();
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
                mouseDragging=true;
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
