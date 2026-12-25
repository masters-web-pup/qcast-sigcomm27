package main

import (
	"crypto/rand"
	"testing"

	"github.com/klauspost/reedsolomon"
	"golang.org/x/crypto/sha3"
)

func benchRS(b *testing.B, dataShards, parityShards int) {
	enc, err := reedsolomon.New(dataShards, parityShards)
	if err != nil {
		b.Fatal(err)
	}
	payload := make([]byte, 256*1024) // 256 KiB STARK proof
	_, _ = rand.Read(payload)

	b.Run("Encode", func(b *testing.B) {
		for i := 0; i < b.N; i++ {
			shards, _ := enc.Split(payload)
			if err := enc.Encode(shards); err != nil {
				b.Fatal(err)
			}
		}
	})

	b.Run("ReconstructMaxLoss", func(b *testing.B) {
		shards, _ := enc.Split(payload)
		_ = enc.Encode(shards)
		b.ResetTimer()
		for i := 0; i < b.N; i++ {
			work := make([][]byte, len(shards))
			copy(work, shards)
			for j := 0; j < parityShards; j++ {
				work[j] = nil
			}
			if err := enc.Reconstruct(work); err != nil {
				b.Fatal(err)
			}
		}
	})
}

func BenchmarkRS_20_16(b *testing.B) { benchRS(b, 16, 4) }
func BenchmarkRS_24_16(b *testing.B) { benchRS(b, 16, 8) }

func BenchmarkKeccak256_Merkle5(b *testing.B) {
	chunk := make([]byte, 16*1024)
	_, _ = rand.Read(chunk)
	sibling := make([]byte, 32)
	_, _ = rand.Read(sibling)

	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		h := sha3.NewLegacyKeccak256()
		h.Write(chunk)
		cur := h.Sum(nil)
		for lvl := 0; lvl < 5; lvl++ {
			h.Reset()
			h.Write(cur)
			h.Write(sibling)
			cur = h.Sum(nil)
		}
	}
}
