using System;
using System.Diagnostics;
using System.Globalization;
using System.Management;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

public static class SensorReader
{
    private const string CpuMonitor = "CpuMonitorListView";
    private const string GpuMonitor = "GpuMonitorListView";
    private const string FanMonitor = "FanMonitorListView";

    private static readonly Condition TextElement =
        new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Text);
    private static readonly Condition RadioButton =
        new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.RadioButton);
    private static readonly Regex Temperature = new Regex(@"^(-?\d+(?:[.,]\d+)?)\s*[°º]\s*C$",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    private static readonly Regex FanSpeed = new Regex(@"^(\d+)\s*RPM$",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    private static bool Report(string name, string text, Regex pattern)
    {
        Match reading = pattern.Match(text.Trim());
        if (!reading.Success) return false;
        Console.WriteLine("GameGaraj\t{0}\t{1}", name, reading.Groups[1].Value.Replace(',', '.'));
        return true;
    }

    private static string ModeName(AutomationElement item)
    {
        string id = item.Current.AutomationId;
        string name = item.Current.Name;
        if (id == "turboMode" || id == "SlientRadio" || id == "OverClockRadio" ||
            name.StartsWith("Turbo", StringComparison.OrdinalIgnoreCase)) return "turbo";
        if (id == "customMode") return "custom";
        if (name.StartsWith("Ofis", StringComparison.OrdinalIgnoreCase) ||
            name.StartsWith("Office", StringComparison.OrdinalIgnoreCase)) return "office";
        if (name.StartsWith("Dengeli", StringComparison.OrdinalIgnoreCase) ||
            name.StartsWith("Balanced", StringComparison.OrdinalIgnoreCase) ||
            name.StartsWith("Gaming", StringComparison.OrdinalIgnoreCase)) return "balanced";
        return null;
    }

    private static string Mode(AutomationElement window)
    {
        foreach (AutomationElement item in window.FindAll(TreeScope.Descendants, RadioButton))
        {
            string mode = ModeName(item);
            object pattern;
            if (mode != null && item.TryGetCurrentPattern(SelectionItemPattern.Pattern, out pattern) &&
                ((SelectionItemPattern)pattern).Current.IsSelected) return mode;
        }
        return null;
    }

    private static bool SelectMode(IntPtr handle, string mode)
    {
        AutomationElement window = AutomationElement.FromHandle(handle);
        if (window.FindFirst(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.AutomationIdProperty, CpuMonitor)) == null) return false;
        if (Mode(window) == mode) return true;
        foreach (AutomationElement item in window.FindAll(TreeScope.Descendants, RadioButton))
        {
            object pattern;
            // Turbo exposes separate submode radios after selection. Use only the main mode control.
            if (ModeName(item) != mode || (mode == "turbo" && item.Current.AutomationId != "turboMode") ||
                !item.Current.IsEnabled || !item.TryGetCurrentPattern(SelectionItemPattern.Pattern, out pattern))
                continue;
            ((SelectionItemPattern)pattern).Select();
            var watch = Stopwatch.StartNew();
            do
            {
                if (Mode(window) == mode) return true;
                Thread.Sleep(120);
            } while (watch.ElapsedMilliseconds < 1700);
            break;
        }
        return false;
    }

    private static bool ReadGameGaraj(IntPtr handle)
    {
        AutomationElement window = AutomationElement.FromHandle(handle);
        var monitors = new OrCondition(
            new PropertyCondition(AutomationElement.AutomationIdProperty, CpuMonitor),
            new PropertyCondition(AutomationElement.AutomationIdProperty, GpuMonitor),
            new PropertyCondition(AutomationElement.AutomationIdProperty, FanMonitor));
        AutomationElementCollection groups = window.FindAll(TreeScope.Descendants, monitors);
        if (groups.Count == 0) return false;

        bool cpu = false, cpuFan = false, gpuFan = false;
        foreach (AutomationElement group in groups)
        {
            string id = group.Current.AutomationId;
            if (id == FanMonitor)
            {
                var rows = group.FindAll(TreeScope.Children,
                    new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem));
                foreach (AutomationElement row in rows)
                {
                    var cells = row.FindAll(TreeScope.Descendants, TextElement);
                    if (cells.Count != 2) continue;
                    string label = cells[0].Current.Name;
                    string speed = cells[1].Current.Name;
                    if (label.StartsWith("İşlemci", StringComparison.OrdinalIgnoreCase) ||
                        label.StartsWith("CPU", StringComparison.OrdinalIgnoreCase))
                        cpuFan = Report("cpuFan", speed, FanSpeed);
                    else if (label.StartsWith("Ekran Kartı", StringComparison.OrdinalIgnoreCase) ||
                             label.StartsWith("GPU", StringComparison.OrdinalIgnoreCase))
                        gpuFan = Report("gpuFan", speed, FanSpeed);
                }
                continue;
            }
            string sensor = id == CpuMonitor ? "cpuTemperature" : "gpuTemperature";
            foreach (AutomationElement entry in group.FindAll(TreeScope.Descendants, TextElement))
            {
                if (!Report(sensor, entry.Current.Name, Temperature)) continue;
                if (id == CpuMonitor) cpu = true;
                break;
            }
        }
        string mode = Mode(window);
        if (mode != null) Console.WriteLine("GameGaraj\tmode\t{0}", mode);
        return cpu && cpuFan && gpuFan;
    }

    private static bool TryGameGaraj(Func<IntPtr, bool> action)
    {
        foreach (Process app in Process.GetProcessesByName("CCUWinUI"))
        using (app)
        {
            try
            {
                if (app.MainWindowHandle != IntPtr.Zero &&
                    app.MainModule.FileName.IndexOf(@"\CCU.WinUI_", StringComparison.OrdinalIgnoreCase) >= 0)
                    return action(app.MainWindowHandle);
            }
            catch (ElementNotAvailableException) { }
            catch (ElementNotEnabledException) { }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
            catch (COMException) { }
            catch (UnauthorizedAccessException) { }
        }
        return false;
    }

    private static bool Read(string scope)
    {
        bool read = false;
        try
        {
            using (var search = new ManagementObjectSearcher(scope,
                "SELECT Identifier, Name, SensorType, Value FROM Sensor WHERE SensorType = 'Temperature' OR SensorType = 'Fan'"))
            using (var sensors = search.Get())
            {
                foreach (ManagementObject sensor in sensors)
                using (sensor)
                {
                    if (sensor["Value"] == null) continue;
                    string value = Convert.ToString(sensor["Value"], CultureInfo.InvariantCulture);
                    string name = Convert.ToString(sensor["Name"]).Replace('\t', ' ').Replace('\r', ' ').Replace('\n', ' ');
                    Console.WriteLine("{0}\t{1}\t{2}\t{3}", sensor["Identifier"], name, sensor["SensorType"], value);
                    read = true;
                }
            }
        }
        catch (ManagementException) { }
        catch (UnauthorizedAccessException) { }
        return read;
    }

    public static int Main(string[] args)
    {
        if (args.Length != 0)
        {
            if (args.Length != 2 || args[0] != "--set-mode") return 2;
            string mode = args[1];
            if (mode != "office" && mode != "balanced" && mode != "turbo") return 2;
            if (!TryGameGaraj(handle => SelectMode(handle, mode))) return 1;
            Console.WriteLine("GameGaraj\tmode\t{0}", mode);
            return 0;
        }
        if (!TryGameGaraj(ReadGameGaraj) && !Read(@"root\LibreHardwareMonitor")) Read(@"root\OpenHardwareMonitor");
        return 0;
    }
}
