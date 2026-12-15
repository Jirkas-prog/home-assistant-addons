-- The first chunk is generated exclusively from byte-escaped data by the parent.
local params, context, code = assert(load(io.read("*a"), "inputs", "t", {}))()
local remaining = 4000
local function emit(...)
  for i = 1, select("#", ...) do
    local text = tostring(select(i, ...))
    if i > 1 then text = "\t" .. text end
    if #text + 1 > remaining then error("Output limit") end
    remaining = remaining - #text
    io.write(text)
  end
  if remaining < 1 then error("Output limit") end
  remaining = remaining - 1
  io.write("\n")
end
local environment = { params=params, context=context, print=emit, pairs=pairs, ipairs=ipairs,
  next=next, type=type, tonumber=tonumber, tostring=tostring, select=select, assert=assert,
  error=error, math=math, string=string, table=table, utf8=utf8 }
local chunk, message = load(code, "script", "t", environment)
if not chunk then io.write(message:sub(1,512)); os.exit(1) end
local ok, result = pcall(chunk)
if not ok then io.write(tostring(result):sub(1,512)); os.exit(1) end
if result ~= nil then emit(result) end
