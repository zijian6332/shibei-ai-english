using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace Shibei {
    internal sealed class Backend : IDisposable {
        internal readonly int Port;
        internal readonly string Origin, Data, Token;
        internal readonly bool Isolated;
        readonly bool connectOnly;
        EventWaitHandle stop;
        Process child;
        internal static string Env(string key) { return Environment.GetEnvironmentVariable(key); }

        internal Backend(int port) {
            Port = port;
            Origin = "http://127.0.0.1:" + port;
            Data = Env("SHIBEI_DESKTOP_DATA_DIR") ?? Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Shibei", "Desktop", port.ToString());
            Directory.CreateDirectory(Data);
            connectOnly = Env("SHIBEI_DESKTOP_NO_START") == "1";
            Isolated = Env("SHIBEI_DESKTOP_TEST_HIDDEN") == "1" && port != 18764 &&
                       !String.IsNullOrEmpty(Env("SHIBEI_DESKTOP_DATA_DIR"));
            Token = Env("SHIBEI_DESKTOP_SESSION") ?? PersistentToken();
            if (Token.Length < 16 || Token.Length > 256 || !System.Text.RegularExpressions.Regex.IsMatch(Token, @"\A[!-~]+\z"))
                throw new InvalidOperationException("会话标识无效，请检查测试环境变量。");
        }
        static string Hex(byte[] b) { return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }
        static string RandomKey() {
            var bytes = new byte[32];
            using (var rng = RandomNumberGenerator.Create()) rng.GetBytes(bytes);
            return Hex(bytes);
        }
        string PersistentToken() {
            var path = Path.Combine(Data, "session.dat");
            if (File.Exists(path))
                return Encoding.ASCII.GetString(ProtectedData.Unprotect(File.ReadAllBytes(path), null, DataProtectionScope.CurrentUser));
            var key = RandomKey();
            File.WriteAllBytes(path, ProtectedData.Protect(Encoding.ASCII.GetBytes(key), null, DataProtectionScope.CurrentUser));
            return key;
        }

        internal bool Local(string url) {
            Uri uri;
            return Uri.TryCreate(url, UriKind.Absolute, out uri) && uri.Scheme == "http"
                && uri.UserInfo == "" && uri.Host == "127.0.0.1" && uri.Port == Port;
        }
        internal bool IsPage(string url) {
            return Local(url) && new Uri(url).AbsolutePath == "/";
        }
        bool Ready() {
            // Never send a session key to an unknown listener on the loopback port.
            // A refused connection on Windows can take several seconds and appear
            // as a timeout. Skip HTTP altogether until a local socket is listening.
            var listeners = System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners();
            if (!Array.Exists(listeners, e => e.Port == Port && (IPAddress.IsLoopback(e.Address)
                || e.Address.Equals(IPAddress.Any) || e.Address.Equals(IPAddress.IPv6Any)))) return false;
            string challenge = RandomKey(), proof;
            using (var mac = new HMACSHA256(Encoding.ASCII.GetBytes(Token)))
                proof = Hex(mac.ComputeHash(Encoding.ASCII.GetBytes(challenge)));
            var req = (HttpWebRequest)WebRequest.Create(Origin + "/ping");
            req.Proxy = null;
            req.AllowAutoRedirect = false;
            // Waitress waits for open client sockets when closing its event loop.
            req.KeepAlive = false;
            req.Timeout = req.ReadWriteTimeout = 1300;
            req.Headers.Add("X-Shibei-Challenge", challenge);
            try {
                using (var res = (HttpWebResponse)req.GetResponse())
                using (var body = new StreamReader(res.GetResponseStream())) {
                    if (res.StatusCode == HttpStatusCode.OK && res.Headers["X-Shibei-Proof"] == proof
                        && body.ReadToEnd().Trim() == "shibei-local-v3") return true;
                }
            } catch (WebException ex) {
                if (ex.Response != null) ex.Response.Dispose();
                if (ex.Status == WebExceptionStatus.ConnectFailure) return false;
            }
            throw new InvalidOperationException("无法确认本机 " + Port + " 端口的拾贝服务身份，请检查是否仍有旧版运行。");
        }
        internal void Start() {
            if (Ready()) return;
            if (!connectOnly) {
                var bin = AppDomain.CurrentDomain.BaseDirectory;
                var root = Path.GetFullPath(Path.Combine(bin, "..", "..", ".."));
                var python = Path.Combine(bin, "runtime", "pythonw.exe");
                if (!File.Exists(python)) python = Path.Combine(root, @"tools\.venv\Scripts\pythonw.exe");
                var script = Path.Combine(root, @"tools\desk\server.py");
                if (!File.Exists(python) || !File.Exists(script))
                    throw new FileNotFoundException("找不到拾贝运行环境或 tools\\desk\\server.py，请检查安装目录。");
                var info = new ProcessStartInfo(python, "\"" + script + "\" --serve") {
                    UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = root
                };
                info.EnvironmentVariables["STUDY_DESK_PORT"] = Port.ToString();
                info.EnvironmentVariables["SHIBEI_DESKTOP_SESSION"] = Token;
                if (String.IsNullOrWhiteSpace(Env("SHIBEI_VOCAB_DATA")))
                    info.EnvironmentVariables["SHIBEI_VOCAB_DATA"] = Path.Combine(bin, "data");
                info.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
                info.EnvironmentVariables.Remove("PYTHONPATH");
                info.EnvironmentVariables.Remove("PYTHONHOME");
                info.EnvironmentVariables.Remove("SHIBEI_DESKTOP_STOP_EVENT");
                if (Env("SHIBEI_DESKTOP_KEEP_SERVICE") != "1") {
                    string name = @"Local\Shibei.Stop." + RandomKey();
                    stop = new EventWaitHandle(false, EventResetMode.ManualReset, name);
                    info.EnvironmentVariables["SHIBEI_DESKTOP_STOP_EVENT"] = name;
                }
                child = Process.Start(info);
            }
            var timer = Stopwatch.StartNew();
            while (timer.Elapsed.TotalSeconds < 45) {
                Thread.Sleep(200);
                if (Ready()) return;
                if (child != null && child.HasExited) break;
            }
            throw new InvalidOperationException("拾贝本机服务未能启动，请查看 logs\\desk.log。");
        }
        public void Dispose() {
            if (stop != null) {
                stop.Set();
                // The Python worker pool allows six seconds to flush pending writes.
                if (child != null) child.WaitForExit(8000);
                stop.Dispose();
            }
            if (child != null) child.Dispose();
        }
    }
}
