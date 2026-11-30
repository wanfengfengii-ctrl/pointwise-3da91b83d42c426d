from html import escape


_DIRECTIONS = {(1, 0): '右', (-1, 0): '左', (0, 1): '上', (0, -1): '下'}


def board_axis_directions(frame):
    return _DIRECTIONS[frame.project_delta(1, 0)], _DIRECTIONS[frame.project_delta(0, 1)]


def render_wall_axes(wall):
    if wall is None:
        return '<p>墙横轴向右，墙纵轴向上。单位为毫米。</p>'
    zones = '、'.join(str(area) for area in wall.blocked) if wall.blocked else '无'
    return (f'<p>{escape(wall.name)}　墙范围 {escape(str(wall.bounds))}。'
            f'墙横轴向右，墙纵轴向上。禁用区 {escape(zones)}。单位为毫米。</p>')


def render_board_axes(frame):
    horizontal, vertical = board_axis_directions(frame)
    return (f'<p id="board-axes">板横轴正向在墙上向{horizontal}，板纵轴正向在墙上向{vertical}。'
            f'板向逆时针 {frame.quarters * 90}°。</p>')


def render_wall_points(points):
    rows = []
    for code, (x, y) in points.items():
        name = escape(code)
        rows.append(f'<tr data-marker="{name}" data-x="{x}" data-y="{y}">'
                    f'<th scope="row">{name}</th><td>{x}</td><td>{y}</td></tr>')
    return ('<table><caption>墙面定位点（mm）</caption>'
            '<thead><tr><th>标号</th><th>横坐标</th><th>纵坐标</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')
