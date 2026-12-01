// GCC 13 has no __builtin_addcll / __builtin_subcll (clang and GCC 14 do). These two stand-ins let the unmodified
// Monad header compile under g++ 13 so that gcov can count its branches. Nothing else is replaced.
#pragma once
static inline unsigned long long zz_addcll(unsigned long long a, unsigned long long b, unsigned long long cin, unsigned long long *cout)
{
    unsigned long long s; bool c1 = __builtin_add_overflow(a, b, &s); bool c2 = __builtin_add_overflow(s, cin, &s); *cout = c1 | c2; return s;
}
static inline unsigned long long zz_subcll(unsigned long long a, unsigned long long b, unsigned long long bin, unsigned long long *bout)
{
    unsigned long long s; bool c1 = __builtin_sub_overflow(a, b, &s); bool c2 = __builtin_sub_overflow(s, bin, &s); *bout = c1 | c2; return s;
}
#define __builtin_addcll zz_addcll
#define __builtin_subcll zz_subcll
