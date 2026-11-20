grep -E 'BUILD_RC=' /workspace/dsh/variants/v377-x0cut/logs/build.log | tail -2
echo '--- errors ---'
grep -nE 'error:|Error:|undefined reference' /workspace/dsh/variants/v377-x0cut/logs/build.log | head -8
echo '--- artifacts ---'
ls -l /workspace/dsh/variants/v377-x0cut/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null
echo '--- kernel objs ---'
ls -l /workspace/dsh/variants/v377-x0cut/proj/build_out/op_kernel/Radius_ascend910b/kernel_0/kernel_meta_*/kernel_meta/ 2>/dev/null | head -8
