"""Zorluk arttıkça kazma süresi nasıl değişiyor? Çalıştır: python bench_difficulty.py"""
import time

from block import Block
from miner import proof_of_work

TRIALS = 5

print(f"{'zorluk':>6} | {'ort. deneme':>12} | {'beklenen (16^d)':>15} | {'ort. süre':>10}")
print("-" * 54)
for difficulty in range(1, 6):
    total_tries, total_time = 0, 0.0
    for t in range(TRIALS):
        block = Block(1, [{"trial": t, "d": difficulty}], "0" * 64)
        start = time.perf_counter()
        proof_of_work(block, difficulty)
        total_time += time.perf_counter() - start
        total_tries += block.nonce + 1
    print(f"{difficulty:>6} | {total_tries / TRIALS:>12,.0f} | {16 ** difficulty:>15,} | {total_time / TRIALS:>9.4f}s")
