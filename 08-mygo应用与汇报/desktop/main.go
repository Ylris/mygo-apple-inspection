package main

import (
	"embed"
	"fmt"
	"io/fs"
	"log"
	"mime"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"sync/atomic"
	"time"
)

//go:embed web
var content embed.FS

func openWindow(url string) error {
	if runtime.GOOS != "windows" {
		return exec.Command("/usr/bin/open", url).Run()
	}
	for _, base := range []string{"ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"} {
		app := filepath.Join(os.Getenv(base), "Microsoft", "Edge", "Application", "msedge.exe")
		if _, err := os.Stat(app); err == nil {
			return exec.Command(app, "--app="+url).Start()
		}
	}
	return exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url).Start()
}

func main() {
	assets, err := fs.Sub(content, "web")
	if err != nil {
		log.Fatal(err)
	}
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		log.Fatal(err)
	}
	host := listener.Addr().String()
	url := "http://" + host + "/"
	mime.AddExtensionType(".mjs", "text/javascript")
	mime.AddExtensionType(".wasm", "application/wasm")
	files := http.FileServer(http.FS(assets))
	var latest atomic.Int64
	latest.Store(time.Now().Unix())
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host || (r.Method != "GET" && r.Method != "HEAD") {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}
		latest.Store(time.Now().Unix())
		if r.URL.Path == "/_mygo_alive" {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		w.Header().Set("X-Content-Type-Options", "nosniff")
		files.ServeHTTP(w, r)
	})
	server := &http.Server{Handler: handler, ReadHeaderTimeout: 10 * time.Second}
	serveOnly := len(os.Args) > 1 && os.Args[1] == "--serve"
	if serveOnly {
		fmt.Println(url)
	} else if err := openWindow(url); err != nil {
		log.Fatal(err)
	}
	go func() {
		stop := make(chan os.Signal, 1)
		signal.Notify(stop, os.Interrupt)
		ticker := time.NewTicker(time.Minute)
		defer ticker.Stop()
		for {
			select {
			case <-stop:
				server.Close()
				return
			case <-ticker.C:
				if !serveOnly && time.Now().Unix()-latest.Load() > 1800 {
					server.Close()
					return
				}
			}
		}
	}()
	if err := server.Serve(listener); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
