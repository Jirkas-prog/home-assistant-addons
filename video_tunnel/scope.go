package filehandler

import (
    "encoding/binary"
    "fmt"
    "os"
    "strconv"

    "github.com/steelbrain/ffmpeg-over-ip/internal/protocol"
)

// File names in the protocol are aliases. Only inherited descriptors from the
// local router are accessible; the encoder cannot supply a host filesystem path.
func descriptor(name string) (string, bool) {
    var key string
    switch name {
    case "/input.mp4":
        key = "VIDEO_TUNNEL_INPUT_FD"
    case "/output.mp4":
        key = "VIDEO_TUNNEL_OUTPUT_FD"
    default:
        return "", false
    }
    fd, err := strconv.Atoi(os.Getenv(key))
    if err != nil || fd < 3 {
        return "", false
    }
    return fmt.Sprintf("/proc/self/fd/%d",fd), true
}

func (h *Handler) ScopedMessage(kind uint8, data []byte) (uint8, []byte, error) {
    if len(data) < 2 { return 0,nil,fmt.Errorf("missing request id") }
    denied := func() (uint8, []byte, error) {
        return protocol.MsgIoError, ioErr(binary.BigEndian.Uint16(data), protocol.FioEACCES), nil
    }
    switch kind {
    case protocol.MsgOpen:
        req, err := protocol.DecodeOpenRequest(data)
        if err != nil { return 0,nil,err }
        path, ok := descriptor(req.Path)
        if !ok || (req.Path == "/input.mp4" && req.Flags != protocol.FioORDONLY) {
            return denied()
        }
        req.Path = path
        return h.HandleMessage(kind,req.Encode())
    case protocol.MsgStat:
        req, err := protocol.DecodePathRequest(data)
        if err != nil { return 0,nil,err }
        path, ok := descriptor(req.Path)
        if !ok { return denied() }
        req.Path = path
        return h.HandleMessage(kind,req.Encode())
    case protocol.MsgRead, protocol.MsgWrite, protocol.MsgSeek, protocol.MsgClose, protocol.MsgFstat, protocol.MsgFtruncate:
        // These use files already opened with the checked mode.
        return h.HandleMessage(kind,data)
    default:
        return denied()
    }
}
