--- @sync entry
-- Enter goes into a hovered folder; on a file, docview opens the selection, or the hovered file when nothing is selected.
-- Only inline readers need Yazi to give up the terminal.
return {
	entry = function()
		local h = cx.active.current.hovered
		if h and h.cha.is_dir then
			ya.emit("enter", {})
		else
			local panes = os.getenv("HERDR_PANE_ID") or (os.getenv("TMUX") and os.getenv("TMUX_PANE"))
			ya.emit("shell", { "docview open %s", block = not panes })
		end
	end,
}
