import pathlib

p = pathlib.Path(r'build\v414_faith\driver.cpp')
s = p.read_text(encoding='utf-8')
s = s.replace('#include <cstring>\n', '#include <cstring>\n#include <fstream>\n#include <iterator>\n')
s = s.replace('''static std::vector<char> read_file(const std::string &p) {
    FILE *f = fopen(p.c_str(), "rb");
    if (!f) { printf("FATAL open %s\\n", p.c_str()); exit(2); }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    std::vector<char> v((size_t)n);
    if (n > 0 && fread(v.data(), 1, (size_t)n, f) != (size_t)n) { exit(2); }
    fclose(f);
    return v;
}

static void write_file(const std::string &p, const void *d, size_t n) {
    FILE *f = fopen(p.c_str(), "wb");
    if (!f) { return; }
    fwrite(d, 1, n, f);
    fclose(f);
}''', '''static std::vector<char> read_file(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) { printf("FATAL open %s\\n", p.c_str()); exit(2); }
    std::vector<char> v((std::istreambuf_iterator<char>(f)),
                        std::istreambuf_iterator<char>());
    return v;
}

static void write_file(const std::string &p, const void *d, size_t n) {
    std::ofstream f(p, std::ios::binary);
    if (!f) { return; }
    f.write((const char *)d, (std::streamsize)n);
}''')
s = s.replace('''        FILE *f = fopen((dir + "/timing_" + rtag + ".csv").c_str(), "w");
        if (f) {
            fprintf(f, "arm,us\\n");
            for (double v : samples[0]) { fprintf(f, "A,%.3f\\n", v); }
            for (double v : samples[1]) { fprintf(f, "B,%.3f\\n", v); }
            fclose(f);
        }''', '''        std::ofstream f(dir + "/timing_" + rtag + ".csv");
        if (f) {
            f << "arm,us\\n";
            for (double v : samples[0]) { f << "A," << v << "\\n"; }
            for (double v : samples[1]) { f << "B," << v << "\\n"; }
        }''')
p.write_text(s, encoding='utf-8', newline='')
print('fopen:', s.count('fopen'), 'fread:', s.count('fread'), 'fwrite:', s.count('fwrite'))
