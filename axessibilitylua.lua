-- axessibilitylua.lua
-- Part of the axessibilitylua package (LPPL 1.3 or later).
-- Generated from axessibilitylua.dtx. Do not edit.

axessibilitylua = axessibilitylua or {}
local M = axessibilitylua
local drops = '{}^_,.;&()[]|!'

local function clean(s)
  local out, k, last = {}, 0, ''
  local function put(x)
    k = k + 1
    out[k] = x
    last = x
  end
  local i, n = 1, #s
  while i <= n do
    local c = s:sub(i, i)
    if c == '\\' then
      local d = s:sub(i + 1, i + 1)
      if d:find('^[A-Za-z]$') then
        local j = i + 1
        while s:sub(j + 1, j + 1):find('^[A-Za-z]$') do j = j + 1 end
        put(s:sub(i, j))
        if s:sub(j + 1, j + 1) == ' ' then
          local nx = s:sub(j + 2, j + 2)
          if nx ~= '' and not drops:find(nx, 1, true) then put(' ') end
          i = j + 2
        else
          i = j + 1
        end
      else
        put(s:sub(i, i + 1))
        i = i + 2
      end
    elseif c == ' ' then
      if last ~= ' ' and k > 0 then put(' ') end
      i = i + 1
    else
      put(c)
      i = i + 1
    end
  end
  s = table.concat(out)
  local b = #s
  while b > 0 and s:sub(b, b) == ' ' do b = b - 1 end
  return s:sub(1, b)
end
local function utf16hex(s)
  local t = {'FEFF'}
  for _, c in utf8.codes(s) do
    if c < 0x10000 then
      t[#t + 1] = string.format('%04X', c)
    else
      c = c - 0x10000
      t[#t + 1] = string.format('%04X', 0xD800 + (c >> 10))
      t[#t + 1] = string.format('%04X', 0xDC00 + (c & 0x3FF))
    end
  end
  return table.concat(t)
end
function M.makehex(src, dst)
  token.set_macro(dst, utf16hex(clean(token.get_macro(src) or '')))
end
