for f in /workspace/dsh/variants/v378-p6tail/logs/build.log /workspace/dsh/variants/v378-p6tail/logs/nohup.log; do
  echo "== $f =="; tail -12 "$f" 2>/dev/null
done
echo '== done marker =='
ls -l /workspace/dsh/variants/v378-p6tail/logs/build.done 2>/dev/null || echo 'no build.done -> still running'
echo '== build_out =='
ls -l /workspace/dsh/variants/v378-p6tail/proj/build_out/ 2>/dev/null | head
