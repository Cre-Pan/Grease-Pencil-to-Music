@echo off
rem Reads which keyboard this PC has and how its lights can be driven, for Doodle Music.
rem It only reads: it changes nothing, sends nothing, and leaves out serial numbers and user names.
rem The result is a text file on the Desktop. The PowerShell part is below the line that starts with #PS.
setlocal
set "DOODLE_SELF=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:DOODLE_SELF,[Text.Encoding]::UTF8); Invoke-Expression $t.Substring($t.LastIndexOf('#PS'+'-START'))"
if "%~1"=="" pause
exit /b
#PS-START
$ErrorActionPreference = 'Continue'
$out = New-Object System.Collections.Generic.List[string]
function Say($t) { $out.Add([string]$t); Write-Host $t }
function Try-Say($name, $block) { try { & $block } catch { Say "$name : $($_.Exception.Message)" } }

Say 'Doodle Music - tastiera e luci'
Say ''
Say '== Computer'
Try-Say 'computer' {
  $c = Get-CimInstance Win32_ComputerSystem; $p = Get-CimInstance Win32_ComputerSystemProduct; $b = Get-CimInstance Win32_BIOS; $w = Get-CimInstance Win32_OperatingSystem
  Say "Marca: $($c.Manufacturer)"
  Say "Modello: $($c.Model)"
  Say "Nome: $($p.Version)"
  Say "Famiglia: $($c.SystemFamily)"
  Say "BIOS: $($b.SMBIOSBIOSVersion)"
  Say "Windows: $($w.Caption) $($w.Version)"
}
Try-Say 'Smart App Control' {
  $s = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction Stop).VerifiedAndReputablePolicyState
  Say ("Controllo intelligente delle app: " + $(switch ($s) { 0 { 'spento' } 1 { 'ACCESO' } 2 { 'in valutazione' } default { "sconosciuto ($s)" } }))
}

Say ''
Say '== Dispositivi HID (VID PID versione | pagina uso | report ingresso uscita feature | nome)'
Try-Say 'HID' {
  Add-Type -TypeDefinition @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text; using Microsoft.Win32.SafeHandles;
public static class DoodleHid {
  [StructLayout(LayoutKind.Sequential)] struct Iface { public int Size; public Guid Class; public int Flags; public IntPtr R; }
  [StructLayout(LayoutKind.Sequential)] struct Attr { public int Size; public ushort Vid, Pid, Ver; }
  [StructLayout(LayoutKind.Sequential)] struct Caps { public ushort Usage, Page, In, Out, Feature; [MarshalAs(UnmanagedType.ByValArray, SizeConst = 27)] public ushort[] Rest; }
  [DllImport("hid.dll")] static extern void HidD_GetHidGuid(out Guid g);
  [DllImport("hid.dll")] static extern bool HidD_GetAttributes(SafeFileHandle h, ref Attr a);
  [DllImport("hid.dll")] static extern bool HidD_GetPreparsedData(SafeFileHandle h, out IntPtr p);
  [DllImport("hid.dll")] static extern bool HidD_FreePreparsedData(IntPtr p);
  [DllImport("hid.dll")] static extern int HidP_GetCaps(IntPtr p, out Caps c);
  [DllImport("hid.dll", CharSet = CharSet.Unicode)] static extern bool HidD_GetProductString(SafeFileHandle h, StringBuilder s, int bytes);
  [DllImport("setupapi.dll", CharSet = CharSet.Unicode)] static extern IntPtr SetupDiGetClassDevsW(ref Guid g, IntPtr e, IntPtr w, int f);
  [DllImport("setupapi.dll")] static extern bool SetupDiEnumDeviceInterfaces(IntPtr s, IntPtr d, ref Guid g, int i, ref Iface o);
  [DllImport("setupapi.dll", CharSet = CharSet.Unicode)] static extern bool SetupDiGetDeviceInterfaceDetailW(IntPtr s, ref Iface i, IntPtr d, int n, out int need, IntPtr x);
  [DllImport("setupapi.dll")] static extern bool SetupDiDestroyDeviceInfoList(IntPtr s);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern SafeFileHandle CreateFileW(string n, uint a, uint s, IntPtr x, uint c, uint f, IntPtr t);
  public static List<string> List() {
    var o = new List<string>(); Guid g; HidD_GetHidGuid(out g);
    IntPtr set = SetupDiGetClassDevsW(ref g, IntPtr.Zero, IntPtr.Zero, 0x12);
    for (int i = 0; ; i++) {
      var f = new Iface(); f.Size = Marshal.SizeOf(typeof(Iface));
      if (!SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref g, i, ref f)) break;
      int need; SetupDiGetDeviceInterfaceDetailW(set, ref f, IntPtr.Zero, 0, out need, IntPtr.Zero);
      IntPtr d = Marshal.AllocHGlobal(need); string path = null;
      Marshal.WriteInt32(d, IntPtr.Size == 8 ? 8 : 6);
      if (SetupDiGetDeviceInterfaceDetailW(set, ref f, d, need, out need, IntPtr.Zero)) path = Marshal.PtrToStringUni(new IntPtr(d.ToInt64() + 4));
      Marshal.FreeHGlobal(d);
      if (path == null) continue;
      using (var h = CreateFileW(path, 0, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {  // no access asked: only what the device says of itself
        if (h.IsInvalid) continue;
        var a = new Attr(); a.Size = Marshal.SizeOf(typeof(Attr)); HidD_GetAttributes(h, ref a);
        var c = new Caps(); IntPtr p; if (HidD_GetPreparsedData(h, out p)) { HidP_GetCaps(p, out c); HidD_FreePreparsedData(p); }
        var s = new StringBuilder(128); HidD_GetProductString(h, s, 254);
        string what = c.Page == 0x59 ? "  <-- Illuminazione dinamica di Windows" : a.Vid == 0x048D ? "  <-- controller luci ITE" : "";
        o.Add(String.Format("{0:X4} {1:X4} {2:X4} | {3:X4} {4:X4} | {5} {6} {7} | {8}{9}", a.Vid, a.Pid, a.Ver, c.Page, c.Usage, c.In, c.Out, c.Feature, s, what));
      }
    }
    SetupDiDestroyDeviceInfoList(set); o.Sort(); return o;
  }
}
'@
  $l = [DoodleHid]::List(); Say "Trovati: $($l.Count)"; $l | ForEach-Object { Say $_ }
}

Say ''
Say '== Funzioni Lenovo (WMI)'
Try-Say 'WMI' {
  $n = Get-CimClass -Namespace root/WMI -ClassName 'LENOVO_*' -ErrorAction SilentlyContinue | Where-Object { $_.CimClassName -match 'LIGHT|GAMEZONE|KEYBOARD|RGB' }
  if (-not $n) { Say 'nessuna' }
  foreach ($k in $n) { Say "$($k.CimClassName): $((@($k.CimClassMethods.Name) -match 'Light|Key|RGB|Led|Color') -join ', ')" }
}
Say ''
Say '== Programmi che comandano le luci'
Try-Say 'programmi' {
  $r = Get-Process | Where-Object { $_.ProcessName -match 'Vantage|LegionZone|LegionSpace|Lenovo Legion Toolkit|LLT|iCUE|OpenRGB|SignalRgb|LightingService' } | Select-Object -ExpandProperty ProcessName -Unique
  if ($r) { $r | ForEach-Object { Say $_ } } else { Say 'nessuno aperto' }
}
$file = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Doodle - tastiera.txt'
[IO.File]::WriteAllLines($file, $out, (New-Object Text.UTF8Encoding $true))
Write-Host ''
Write-Host "Fatto. Manda a Claude il file sul Desktop: $file" -ForegroundColor Green
