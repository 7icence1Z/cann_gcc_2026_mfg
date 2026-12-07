set +e
V=/workspace/dsh/variants/v564-lay-alwvg
ls $V/logs/
grep -hE 'BUILD_RC=|error:' $V/logs/build.log 2>/dev/null | head -6
ls $V/install 2>/dev/null | head -3
pgrep -af 'v564' | head -3
echo V564DONE
