// Sloth.exe: what the Start menu shortcut and "Start with Windows" open, so that Windows shows the name Sloth and
// its icon where it would show Python's: in the list of apps that start with Windows and on the shortcut.
//
// It only starts Sloth (pythonw -m sloth, from the .venv beside it) and ends. The installer compiles it on the
// person's own machine with the C# compiler that comes with Windows, so no program made elsewhere is downloaded.
// The name Windows shows is the title below; the icon is given to the compiler.

using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

[assembly: AssemblyTitle("Sloth")]
[assembly: AssemblyProduct("Sloth")]
[assembly: AssemblyDescription("Reads the selected text aloud")]

static class Launcher
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int MessageBoxW(IntPtr owner, string text, string caption, uint type);

    const uint IconWarning = 0x30;

    static int Main()
    {
        string root = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        string pythonw = Path.Combine(root, ".venv", "Scripts", "pythonw.exe");
        try
        {
            if (!File.Exists(pythonw)) throw new FileNotFoundException(pythonw);
            var start = new ProcessStartInfo(pythonw, "-m sloth") { WorkingDirectory = root, UseShellExecute = false };
            using (Process.Start(start)) { }
            return 0;
        }
        catch (Exception)
        {
            // Only ASCII in this file, so it compiles the same whatever the machine's code page: hence the escapes.
            bool portuguese = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "pt";
            string text = portuguese
                ? "O Sloth n\u00e3o p\u00f4de abrir: n\u00e3o encontrei\n" + pythonw + "\n\nRode o instalador de novo."
                : "Sloth could not start: I could not find\n" + pythonw + "\n\nRun the installer again.";
            MessageBoxW(IntPtr.Zero, text, "Sloth", IconWarning);
            return 1;
        }
    }
}
