import io,os,shutil
SRC='ops/radius/v373-ntab'; DST='ops/radius/v382-wsink'
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC,DST)
io.open(DST+'/NOTES.md','w',encoding='utf-8',newline='').write(
 '# v382-wsink ?? RadiusGridScan ?????? 163 ????\n\n????? sid?\n')
print('copied',DST)
