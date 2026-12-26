--- @sync entry
-- Enter goes into a hovered folder; on a file, docview opens the selection, or the hovered file when nothing is selected.
-- Outside Herdr the reader needs this terminal, so Yazi steps aside until the reader exits.
return {
	entry = function()
		local h = cx.active.current.hovered
		if h and h.cha.is_dir then
			ya.emit("enter", {})
		else
			ya.emit("shell", { "docview open %s", block = os.getenv("HERDR_PANE_ID") == nil })
		end
	end,
}
