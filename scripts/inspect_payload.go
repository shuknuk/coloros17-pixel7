// Inspect OTA metadata without extracting or flashing any partition.
package main

import (
	"encoding/json"
	"fmt"
	"github.com/ssut/payload-dumper-go/payload"
	"google.golang.org/protobuf/encoding/protojson"
	"os"
)

func main() {
	if len(os.Args) != 3 {
		panic("usage: inspect-payload INPUT OUTPUT.json")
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
	image, err := payload.NewFromReaderAt(file, stat.Size())
	if err != nil {
		panic(err)
	}
	raw, err := (protojson.MarshalOptions{UseProtoNames: true}).Marshal(image.Manifest())
	if err != nil {
		panic(err)
	}
	var manifest any
	if err = json.Unmarshal(raw, &manifest); err != nil {
		panic(err)
	}
	report := map[string]any{"header": image.Header(), "is_delta": image.IsDelta(), "partitions": image.Partitions(), "manifest": manifest}
	out, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		panic(err)
	}
	if err = os.WriteFile(os.Args[2], append(out, '\n'), 0644); err != nil {
		panic(err)
	}
	fmt.Println(os.Args[2])
}
