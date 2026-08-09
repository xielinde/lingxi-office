from . import docs, meeting, merge, sheets, slides

TOOLS = {
    "slides": slides,
    "doc": docs,
    "sheet": sheets,
    "meeting": meeting,
    "merge": merge,
}


def run_tool(tool: str, params: dict):
    mod = TOOLS.get(tool)
    if mod is None:
        raise ValueError(f"未知工具：{tool}")
    return mod.generate(**params)

