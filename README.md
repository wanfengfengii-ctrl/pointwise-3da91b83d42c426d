# 青禾社区壁画挂装校样

制作桌登记实测板样，装配员在展墙上试装，校样员在浏览器核对和修正定位点，安装组按正式挂装图号放线。工作校样在交图后可以继续修改。

## 运行

使用 Python 3.11 标准库，无需安装依赖。从项目目录运行：

```sh
python3 -B -m browser.http serve --db workshop.sqlite3
```

浏览器打开终端打印的本地地址。首页可登记板样、打开工作校样和未试装的校样、按号领图。使用 `python3 -B -m browser.http init --db workshop.sqlite3` 可单独初始化。固定样例是一面有两个禁用区的展墙、一个板样版和两张校样。重复初始化补缺项，保留已有板版、工作位置、动作和正式图。

平台物化后使用 `python3 -B check_project.py` 执行完整回归。在独立目录中也可用 `python3 -B -m unittest discover -s tests -t . -v` 执行同一套具名测试。运行 `python3 -B -m samples.demo` 可走一遍临时工作库中的真实 HTTP 试装、转向、微调、领图和重开流程。演示及测试的数据库放在各自的临时目录。

## 放线规则

墙面向右、向上分别为正。试装填入版号、墙、原点及逆时针四分之一转数（0 至 3）。定位点由墙原点加旋转后的板坐标得到。板的四角经同一换算后取墙轴范围。墙边可用，禁区只排除其内部。板与禁区内部有面积重叠时不能试装，定位点也不能进入禁区内部。所有值使用整数毫米。一个 8×4 mm 板在 (10,10) 同向试装时，板标 (1,0) 的墙点为 (11,10)。

板标在同一版内具名且唯一，板版一经登记即可按原号读取。重新试装成功会开始一段新的挂装动作。转向保持原点，板向微调随板轴，墙向微调沿墙轴。保留的校样表单可以继续修正现存同标。撤销按该段试装中的有效转向号办理，并复核重算后的轮廓及定位点。微调只改变施工定位点。挂装图签出时保存固定坐标、板样版、墙面、校样与来源动作。

## HTTP 表单接口

| 方法及路径 | 表单或查询字段 | 成功结果 |
| --- | --- | --- |
| `GET /` | | 板样登记、校样入口、图号领取 |
| `POST /patterns` | `name`, `width`, `height`, `markers`。每行一组三列 CSV，依次为标号、板横坐标、板纵坐标 | 201，登记的板样版 |
| `GET /patterns/{revision}` | | 原版尺寸与标表 |
| `GET /proofs/{proof}` | | 工作校样与表单，含空校样 |
| `POST /proofs/{proof}/place` | `revision`, `wall`, `x`, `y`, `quarters` | 受理的实际位置与点表 |
| `POST /proofs/{proof}/turn` | `quarters`（1 至 3） | 实际墙点与可撤销的转向号 |
| `POST /proofs/{proof}/nudge` | `marker`, `reference`（`board` 或 `wall`）, `axis`（`x` 或 `y`）, `millimetres`（有符号整数） | 实际墙点 |
| `POST /proofs/{proof}/undo` | `turn` | 撤销后的实际墙点 |
| `POST /proofs/{proof}/freeze` | `name` | 201，正式图及其永久领取入口 |
| `GET /sheets/{number}` | | 按原号领取冻结内容 |
| `GET /sheets` | `number` | 同一领取结果 |

提交使用 `application/x-www-form-urlencoded`，响应为 UTF-8 HTML。未知资源、定位标或有效转向号返回 404。格式非法返回 400。合法格式但无法办理的候选返回 422 并给出原因；试装、微调或撤销被拒绝时仍可继续使用原工作校样。`article#proof` 和 `article#sheet` 提供来源属性，定位点行提供 `data-marker`、`data-x` 和 `data-y`，便于直接核对页面上显示的数据。
