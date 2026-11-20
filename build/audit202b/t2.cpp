#include <cstdio>
#include <random>
static std::mt19937_64 g(20261118ULL);
int main(){ printf("ok %llu\n",(unsigned long long)g()); return 0; }
