-- A tab switch need not emit cd. Publish only the active directory, never the hovered entry.
local fd = os.getenv("DOCVIEW_CWD_FD")
if fd and fd:match("^%d+$") then
	local function publish()
		local out = io.open("/proc/self/fd/" .. fd, "w")
		if out then
			out:write(tostring(cx.active.current.cwd))
			out:close()
		end
	end
	ps.sub("cd", publish)
	ps.sub("tab", publish)
end
