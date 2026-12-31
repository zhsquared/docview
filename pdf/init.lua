-- The preview needs a nonzero file column, but the browser already shows the list.
function Current:redraw() return {} end
function Current:click() end
function Current:scroll(_, step) ya.emit("seek", { step }) end

function Status:redraw()
	local page = self._tab.preview.skip + 1
	local label = (" Page %d   Up/Down: turn   q: close   "):format(page) .. self:name()
	return { ui.Line(label):area(self._area):style(th.status.overall) }
end
