// Narrow Chrome native-messaging bridge. No arbitrary commands or paths from callers.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

internal static class TranyVidHost {
    const string Name = "com.tranyvid.host";
    const string Endpoint = "http://127.0.0.1:18745/settings";
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static readonly string Data = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "TranyVid");

    static byte[] ReadExactly(Stream stream, int count) {
        byte[] bytes = new byte[count];
        int offset = 0;
        while (offset < count) {
            int read = stream.Read(bytes, offset, count - offset);
            if (read == 0) throw new EndOfStreamException();
            offset += read;
        }
        return bytes;
    }

    static Dictionary<string, object> ReadMessage(Stream stream) {
        int count = BitConverter.ToInt32(ReadExactly(stream, 4), 0);
        if (count < 2 || count > 16384) throw new InvalidDataException("Invalid message length");
        return Json.Deserialize<Dictionary<string, object>>(
            new UTF8Encoding(false, true).GetString(ReadExactly(stream, count)));
    }

    static void WriteMessage(object result) {
        byte[] bytes = Encoding.UTF8.GetBytes(Json.Serialize(result));
        Stream output = Console.OpenStandardOutput();
        byte[] len = BitConverter.GetBytes(bytes.Length);
        output.Write(len, 0, len.Length);
        output.Write(bytes, 0, bytes.Length);
        output.Flush();
    }

    static bool IsAllowed(string origin) {
        if (!Regex.IsMatch(origin ?? "", @"^chrome-extension://[a-p]{32}/$")) return false;
        string manifest = File.ReadAllText(Path.Combine(Data, "native-host.json"));
        var obj = Json.Deserialize<Dictionary<string, object>>(manifest);
        if ((string)obj["name"] != Name) return false;
        var origins = obj["allowed_origins"] as System.Collections.IEnumerable;
        if (origins == null) return false;
        foreach (object value in origins) {
            if (String.Equals(value as string, origin, StringComparison.Ordinal)) return true;
        }
        return false;
    }

    static string ReadToken() {
        try {
            string token = File.ReadAllText(Path.Combine(Data, "token.txt")).Trim();
            return Regex.IsMatch(token, "^[a-f0-9]{64}$") ? token : null;
        } catch (IOException) { return null; }
    }

    static string Probe() {
        string token = ReadToken();
        if (token == null) return null;
        try {
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(Endpoint);
            req.Proxy = null;
            req.AllowAutoRedirect = false;
            req.Timeout = 1200;
            req.ReadWriteTimeout = 1200;
            req.Headers["X-TranyVid-Token"] = token;
            using (HttpWebResponse response = (HttpWebResponse)req.GetResponse()) {
                if (response.StatusCode != HttpStatusCode.OK) return null;
                using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8)) {
                    var settings = Json.Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
                    if (settings != null && settings.ContainsKey("folder") &&
                        settings.ContainsKey("parallel") && settings.ContainsKey("paused"))
                        return token;
                }
            }
        } catch (WebException) { }
        catch (IOException) { }
        catch (InvalidOperationException) { }
        catch (ArgumentException) { }
        return null;
    }

    static bool PortOpen() {
        try {
            using (var client = new TcpClient()) {
                var ar = client.BeginConnect(IPAddress.Loopback, 18745, null, null);
                if (!ar.AsyncWaitHandle.WaitOne(350)) return false;
                client.EndConnect(ar);
                return true;
            }
        } catch (SocketException) { return false; }
    }

    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    struct StartupInfo {
        public int cb;
        public string lpReserved, lpDesktop, lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars,
            dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct ProcessInfo {
        public IntPtr hProcess, hThread;
        public int processId, threadId;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool CreateProcess(string application, StringBuilder commandLine,
        IntPtr processAttributes, IntPtr threadAttributes, bool inheritHandles, uint flags,
        IntPtr environment, string currentDirectory, ref StartupInfo startup, out ProcessInfo process);
    [DllImport("kernel32.dll")]
    static extern bool CloseHandle(IntPtr handle);

    static void Launch() {
        // The build lives in <installation>/build; no path comes from Chrome.
        string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
        string python = Path.Combine(root, ".venv", "Scripts", "pythonw.exe");
        string script = Path.Combine(root, "backend", "background_launcher.py");
        if (!File.Exists(python) || !File.Exists(script)) throw new FileNotFoundException("Installation incomplete");
        // A persistent child must inherit no native messaging handles, otherwise
        // Chrome may wait indefinitely for its short-lived bridge to exit.
        StartupInfo startup = new StartupInfo();
        startup.cb = Marshal.SizeOf(typeof(StartupInfo));
        ProcessInfo process;
        string quote = ((char)34).ToString();
        StringBuilder command = new StringBuilder(quote + python + quote + " -u " + quote + script + quote);
        if (!CreateProcess(python, command, IntPtr.Zero, IntPtr.Zero, false,
                           0x08000000, IntPtr.Zero, root, ref startup, out process))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
    }

    static object Ensure() {
        string token = Probe();
        if (token != null) return new { ok = true, token = token, started = false };
        bool started = !PortOpen();
        if (started) Launch();
        Stopwatch clock = Stopwatch.StartNew();
        while (clock.ElapsedMilliseconds < 15000) {
            token = Probe();
            if (token != null) return new { ok = true, token = token, started = started };
            Thread.Sleep(350);
        }
        return new { ok = false, error = "Silnik lokalny nie odpowiedzial. Sprawdz instalacje i port 18745." };
    }

    static int Main(string[] args) {
        try {
            if (args.Length == 0 || !IsAllowed(args[0])) {
                WriteMessage(new { ok = false, error = "Niedozwolone rozszerzenie." });
                return 1;
            }
            var message = ReadMessage(Console.OpenStandardInput());
            object action;
            if (message == null || message.Count != 1 || !message.TryGetValue("action", out action) ||
                !String.Equals(action as string, "ensure", StringComparison.Ordinal)) {
                WriteMessage(new { ok = false, error = "Nieznane polecenie." });
                return 1;
            }
            WriteMessage(Ensure());
            return 0;
        } catch (Exception) {
            // Do not leak local paths, command lines or tokens in error output.
            try { WriteMessage(new { ok = false, error = "Nie udalo sie uruchomic lokalnego silnika." }); }
            catch { }
            return 1;
        }
    }
}
