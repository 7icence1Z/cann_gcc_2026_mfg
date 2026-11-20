#include <cstdio>
#include <vector>
#include <cstdint>
int main(){ printf("hello\n"); fflush(stdout); std::vector<int64_t> v(4, 0x7fffffffffffffffLL); printf("v0=%lld\n",(long long)v[0]); return 0; }
