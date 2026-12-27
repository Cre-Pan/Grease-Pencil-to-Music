#!/bin/bash
# throwaway: what WKWebView allows on the simulator
set -ex
cd "$(dirname "$0")"
UDID=$(xcrun simctl list devices available -j | python3 -c "import json,sys; d=json.load(sys.stdin)['devices']; print([x['udid'] for k in sorted(d) if 'iOS' in k for x in d[k] if 'iPad' in x['name']][-1])")
xcrun simctl boot "$UDID"; xcrun simctl bootstatus "$UDID" -b
for v in plain bound; do
  A=$v.app; mkdir -p $A
  xcrun -sdk iphonesimulator swiftc -parse-as-library -target arm64-apple-ios17.0-simulator probe.swift -o $A/Probe
  /usr/libexec/PlistBuddy -c "Add CFBundleIdentifier string io.probe.$v" -c "Add CFBundleExecutable string Probe" -c "Add CFBundleName string Probe" -c "Add CFBundlePackageType string APPL" -c "Add CFBundleVersion string 1" -c "Add CFBundleShortVersionString string 1" -c "Add UILaunchScreen dict" $A/Info.plist
  if [ $v = bound ]; then /usr/libexec/PlistBuddy -c "Add WKAppBoundDomains array" -c "Add WKAppBoundDomains:0 string cre-pan.github.io" -c "Add WKAppBoundDomains:1 string app:" $A/Info.plist; fi
  codesign -s - -f $A
  xcrun simctl install "$UDID" $A
  perl -e 'alarm 150; exec @ARGV' xcrun simctl launch --console-pty "$UDID" io.probe.$v | tee $v.log | grep PROBE || true
done
