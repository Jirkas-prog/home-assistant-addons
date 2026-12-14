package filehandler

import (
    "os"
    "strconv"
    "testing"
    "github.com/steelbrain/ffmpeg-over-ip/internal/protocol"
)

func TestVideoScope(t *testing.T) {
    source, err := os.CreateTemp(t.TempDir(), "sample")
    if err != nil {t.Fatal(err)}
    defer source.Close()
    t.Setenv("VIDEO_TUNNEL_INPUT_FD",strconv.Itoa(int(source.Fd())))
    handler:=NewHandler()
    defer handler.CloseAll()
    for _, test := range []struct{path string; flags uint32; want uint8}{
        {"/input.mp4",protocol.FioORDONLY,protocol.MsgOpenOk},
        {"/input.mp4",protocol.FioOTRUNC,protocol.MsgIoError},
        {"/elsewhere",protocol.FioORDONLY,protocol.MsgIoError},
    } {
        msg:=(&protocol.OpenRequest{RequestID:1,FileID:uint16(5+test.flags),Flags:test.flags,Path:test.path}).Encode()
        got,_,e:=handler.ScopedMessage(protocol.MsgOpen,msg)
        if e!=nil || got!=test.want {t.Fatalf("open %s %d: %v %v",test.path,test.flags,got,e)}
    }
    for _, kind:=range []uint8{protocol.MsgRename,protocol.MsgUnlink,protocol.MsgMkdir,protocol.MsgListDir} {
        got,_,err:=handler.ScopedMessage(kind,[]byte{0,7})
        if err!=nil || got!=protocol.MsgIoError {t.Fatal(kind,got,err)}
    }
}
