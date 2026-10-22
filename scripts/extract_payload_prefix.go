// Extract complete partitions from a growing, stored-payload OTA download.
// Operation and final image SHA-256 checks remain enabled.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/ssut/payload-dumper-go/payload"
	"io"
	"os"
	"strconv"
	"strings"
)

type downloadedRange struct{ Start, End, Next int64 }
type checkpoint struct {
	Size   int64
	Prefix int64
	Ranges []downloadedRange
}

func (c checkpoint) covers(start, end int64) bool {
	for start < end {
		next := start
		if start < c.Prefix {
			next = c.Prefix
		}
		for _, r := range c.Ranges {
			if r.Start <= start && start < r.Next && r.Next > next {
				next = r.Next
			}
		}
		if next == start {
			return false
		}
		start = next
	}
	return true
}

func main() {
	if len(os.Args) != 6 {
		panic("usage: extract-prefix ZIP OFFSET PAYLOAD_SIZE OUTPUT PARTITIONS")
	}
	offset, err := strconv.ParseInt(os.Args[2], 10, 64)
	if err != nil {
		panic(err)
	}
	size, err := strconv.ParseInt(os.Args[3], 10, 64)
	if err != nil {
		panic(err)
	}
	file, err := os.Open(os.Args[1])
	if err != nil {
		panic(err)
	}
	defer file.Close()
	stat, err := file.Stat()
	if err != nil {
		panic(err)
	}
	var state *checkpoint
	if strings.HasSuffix(os.Args[1], ".partial") {
		name := strings.TrimSuffix(os.Args[1], ".zip.partial") + ".ranges.json"
		raw, readErr := os.ReadFile(name)
		if readErr != nil {
			panic("partial extraction requires download checkpoint: " + readErr.Error())
		}
		state = new(checkpoint)
		if err = json.Unmarshal(raw, state); err != nil {
			panic(err)
		}
		if state.Size != stat.Size() || !state.covers(0, offset+24) {
			panic("invalid download checkpoint")
		}
	}
	image, err := payload.NewFromReaderAt(io.NewSectionReader(file, offset, size), size)
	if err != nil {
		panic(err)
	}
	selected := strings.Split(os.Args[5], ",")
	for _, name := range selected {
		found := false
		for _, part := range image.Manifest().GetPartitions() {
			if part.GetPartitionName() != name {
				continue
			}
			found = true
			for _, op := range part.GetOperations() {
				if op.GetDataLength() == 0 {
					continue
				}
				start := offset + 24 + int64(image.Header().ManifestLen) + int64(image.Header().MetadataSignatureLen) + int64(op.GetDataOffset())
				end := start + int64(op.GetDataLength())
				if end > stat.Size() || (state != nil && !state.covers(start, end)) {
					panic(fmt.Sprintf("%s is not completely downloaded: missing range %d..%d", name, start, end))
				}
			}
		}
		if !found {
			panic("unknown partition: " + name)
		}
	}
	err = image.Extract(context.Background(), payload.ExtractOptions{OutputDir: os.Args[4], Partitions: selected, Concurrency: 2})
	if err != nil {
		panic(err)
	}
	fmt.Println("Payload operation and final image hashes verified:", os.Args[5])
}
