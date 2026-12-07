import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]; B=pathlib.Path(__file__).resolve().parent
s=(ROOT/'build/devlab9502_out/driver3.cpp').read_text(encoding='utf-8')
s=s.replace('(void)0;', 'if (argc > 10) { std::ofstream out(argv[10], std::ios::binary); out.write(got.data(), got.size()); }')
(B/'driver.cpp').write_text(s,encoding='utf-8',newline='\n')
sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
dl.put_file(B/'driver.cpp','/tmp/bench_c4c5_40aiv/driver.cpp')
