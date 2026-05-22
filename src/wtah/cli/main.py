"""WTAH CLI — 水处理智能体编排系统命令行入口。

三输入工作流:
    wtah design <项目名> --info <yaml> --drawing <pdf> --equipment <xlsx>
"""

import asyncio
import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ..agents import (
    AgentInput,
    EvaluatorAgent,
    GeneratorAgent,
    PlannerAgent,
    ReviewerAgent,
)
from ..checklist import FeatureChecklist, ProgressTracker
from ..contracts import SprintContract
from ..export import DocxReportGenerator, ReportGenerator
from ..harness import AgentLoop
from ..input import DrawingParser, EquipmentParser, ProjectInfoParser
from ..sandbox.executor import SandboxExecutor
from ..session import SessionManager
from ..verification import (
    ConflictReport,
    ConsistencyChecker,
    ReverseChecker,
    StandardChecker,
)

app = typer.Typer(name="wtah", help="水处理智能体编排系统 CLI")
console = Console()

DEFAULT_PROJECTS_DIR = Path.home() / ".wtah" / "projects"


# ─── 主命令：三输入设计 ─────────────────────────────

@app.command()
def design(
    project_name: str = typer.Argument(..., help="项目名称"),
    info: Path = typer.Option(..., "--info", "-i", help="项目概况文件 (.yaml/.json)"),
    drawing: Optional[Path] = typer.Option(
        None, "--drawing", "-d", help="平面布置图 (.pdf/.dwg)"
    ),
    equipment: Optional[Path] = typer.Option(
        None, "--equipment", "-e", help="设备清单 (.xlsx/.xls)"
    ),
    output: Path = typer.Option(
        Path("设计方案.docx"), "--output", "-o", help="输出方案文件路径"
    ),
    format: str = typer.Option(
        "docx", "--format", "-f", help="输出格式 (docx/md)"
    ),
    projects_dir: Optional[Path] = typer.Option(
        None, "--dir", help="项目数据目录"
    ),
) -> None:
    """三输入完整设计流程：项目概况 → 图纸 → 设备清单 → 设计方案。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR

    # ─── 1. 解析三输入 ───
    console.print(f"\n[bold cyan]═══ WTAH 设计流程 ═══[/]")
    console.print(f"[bold]项目: {project_name}[/]\n")

    # 1.1 项目概况
    console.print("[dim]→ 解析项目概况...[/]", end=" ")
    info_parser = ProjectInfoParser()
    project_info = info_parser.parse(info)
    if not project_info.project_name:
        project_info.project_name = project_name
    console.print(f"[green]OK[/] — 水量 {project_info.flow_rate} m³/d, "
                   f"{len(project_info.water_quality)} 项水质指标")

    # 1.2 图纸
    drawing_data = None
    if drawing and drawing.exists():
        console.print("[dim]→ 解析图纸...[/]", end=" ")
        drawing_parser = DrawingParser()
        drawing_data = drawing_parser.parse(drawing)
        console.print(f"[green]OK[/] — {drawing_data.page_count} 页, "
                       f"{len(drawing_data.structures)} 个构筑物, "
                       f"{len(drawing_data.dimensions)} 个尺寸标注")
    elif drawing:
        console.print(f"[yellow]⚠ 图纸文件不存在: {drawing}[/]")

    # 1.3 设备清单
    equipment_sheets = []
    equipment_items = []
    if equipment and equipment.exists():
        console.print("[dim]→ 解析设备清单...[/]", end=" ")
        eq_parser = EquipmentParser()
        equipment_sheets = eq_parser.parse(equipment)
        for sheet in equipment_sheets:
            equipment_items.extend(sheet.items)
        console.print(f"[green]OK[/] — {len(equipment_sheets)} 个Sheet, "
                       f"{len(equipment_items)} 项设备")

        # 显示前5项
        if equipment_items:
            eq_table = Table(title="导入设备 (前5项)")
            eq_table.add_column("构筑物", style="cyan")
            eq_table.add_column("名称")
            eq_table.add_column("规格")
            eq_table.add_column("数量")
            for item in equipment_items[:5]:
                eq_table.add_row(
                    item.structure, item.name,
                    item.spec[:40] if len(item.spec) > 40 else item.spec,
                    f"{item.quantity}{item.unit}",
                )
            console.print(eq_table)
    elif equipment:
        console.print(f"[yellow]⚠ 设备清单文件不存在: {equipment}[/]")

    # ─── 2. 初始化会话 ───
    console.print("\n[dim]→ 初始化会话...[/]", end=" ")
    import time
    session_id = f"{project_name}-{time.time():.0f}"
    session_mgr = SessionManager(projects)
    state = session_mgr.create(session_id, project_name)

    # 保存项目综合数据
    project_data = {
        "project_name": project_info.project_name,
        "project_id": project_name,
        "session_id": session_id,
        "flow_rate": project_info.flow_rate,
        "discharge_standard": project_info.discharge_standard,
        "water_quality": project_info.water_quality,
        "company": project_info.company,
        "background": project_info.background,
        "drawing_source": str(drawing) if drawing else "",
        "equipment_source": str(equipment) if equipment else "",
    }
    data_path = session_mgr._session_path(session_id) / "project.json"
    data_path.write_text(json.dumps(project_data, ensure_ascii=False, indent=2))
    console.print(f"[green]OK[/] — {session_id}")

    # ─── 3. 四智能体流水线 ───

    # 3.1 Planner
    console.print("\n[bold]═══ 阶段 1/4: Planner — 需求分析 → 工艺推荐 ═══[/]")
    planner = PlannerAgent()
    planner_input = AgentInput(
        session_id=session_id,
        project_id=project_name,
        data={
            "water_quality": project_info.water_quality,
            "flow_rate": project_info.flow_rate,
            "discharge_standard": project_info.discharge_standard,
            "drawing_data": drawing_data,
            "equipment_items": equipment_items,
            "company": project_info.company,
            "background": project_info.background,
        },
    )
    try:
        planner_result = asyncio.run(planner.run(planner_input, session_mgr))
        console.print(planner_result.content)
    except Exception as e:
        console.print(f"[red]Planner 错误: {e}[/]")
        return

    # 3.2 Generator
    console.print("\n[bold]═══ 阶段 2/4: Generator — 逐步实现设计 ═══[/]")
    gen = GeneratorAgent(work_dir=session_mgr._session_path(session_id))
    gen_input = AgentInput(
        session_id=session_id,
        project_id=project_name,
        data={
            "flow_rate": project_info.flow_rate,
            "water_quality": project_info.water_quality,
            "discharge_standard": project_info.discharge_standard,
            "imported_equipment": [
                {
                    "structure": it.structure,
                    "name": it.name,
                    "spec": it.spec,
                    "unit": it.unit,
                    "quantity": it.quantity,
                    "unit_price": it.unit_price,
                    "total_price": it.total_price,
                    "remark": it.remark,
                }
                for it in equipment_items
            ],
            "routes": planner_result.structured_data.get("routes", []),
            "structures_from_drawing": planner_result.structured_data.get(
                "structures_from_drawing", []
            ),
        },
    )
    try:
        gen_result = asyncio.run(gen.run(gen_input, session_mgr))
        console.print(gen_result.content)
    except Exception as e:
        console.print(f"[red]Generator 错误: {e}[/]")
        return

    # 3.3 Evaluator
    console.print("\n[bold]═══ 阶段 3/4: Evaluator — 规范校验 + 图纸校核 ═══[/]")
    evaluator = EvaluatorAgent()
    eval_input = AgentInput(
        session_id=session_id,
        project_id=project_name,
        data={
            "calc_results": gen_result.structured_data.get("calculations", []),
            "user_overrides": {},
            "structures_from_drawing": planner_result.structured_data.get(
                "structures_from_drawing", []
            ),
        },
    )
    try:
        eval_result = asyncio.run(evaluator.run(eval_input, session_mgr))
        console.print(eval_result.content)
    except Exception as e:
        console.print(f"[red]Evaluator 错误: {e}[/]")
        eval_result = None

    # 3.4 Reviewer
    console.print("\n[bold]═══ 阶段 4/4: Reviewer — 整体方案审查 ═══[/]")
    reviewer = ReviewerAgent()
    review_input = AgentInput(
        session_id=session_id,
        project_id=project_name,
        data={
            "flow_rate": project_info.flow_rate,
            "water_quality": project_info.water_quality,
            "routes": planner_result.structured_data.get("routes", []),
            "calculations": gen_result.structured_data.get("calculations", []),
            "equipment_count": len(equipment_items),
            "eval_passed": eval_result.structured_data.get("passed", True) if eval_result else True,
        },
    )
    try:
        review_result = asyncio.run(reviewer.run(review_input, session_mgr))
        console.print(review_result.content)
    except Exception as e:
        console.print(f"[red]Reviewer 错误: {e}[/]")

    # ─── 4. 导出方案 ───
    console.print(f"\n[bold cyan]═══ 导出方案文档 ═══[/]")

    # 汇集所有结构化数据
    sd = planner_result.structured_data
    gsd = gen_result.structured_data

    routes = sd.get("routes", [])
    structures = sd.get("structures_from_drawing", [])
    water_analysis = sd.get("water_analysis", {})
    discharge_limits = sd.get("discharge_limits", {})

    calculations = gsd.get("calculations", [])
    equipment_from_gen = gsd.get("equipment", [])
    capex_items = gsd.get("capex_items", [])
    opex_items_data = gsd.get("opex_items", [])

    cost_data = gsd.get("cost", {})
    capex_breakdown = cost_data.get("capex_breakdown_cny", {})
    opex_breakdown = cost_data.get("opex_annual_cny", {})

    # 构建13章所需全部数据
    flow_stages = routes[0].get("stages", []) if routes else []
    render_kwargs = dict(
        project_name=project_info.project_name,
        flow_rate=project_info.flow_rate,
        discharge_standard=project_info.discharge_standard,
        water_quality=project_info.water_quality,
        water_analysis=water_analysis.get("key_concerns", []),
        routes=routes,
        flow_diagram=" → ".join(flow_stages) if flow_stages else "",
        company=project_info.company,
        background=project_info.background,
        discharge_limits=discharge_limits,
        structures=structures,
        equipment=equipment_items if equipment_items else equipment_from_gen,
        capex_equipment=capex_items or equipment_items,
        capex_subtotal=sum(
            it.get("total_price", 0) if isinstance(it, dict) else it.total_price
            for it in (equipment_items or [])
        ) or capex_breakdown.get("equipment", 0),
        capex_other=[
            {"name": "管道阀门件", "amount": capex_breakdown.get("equipment", 0) * 0.1, "remark": "含管材、阀门及配件"},
            {"name": "电气电缆及电柜", "amount": capex_breakdown.get("equipment", 0) * 0.12, "remark": "含配电柜、电缆"},
            {"name": "仪表自控", "amount": capex_breakdown.get("equipment", 0) * 0.08, "remark": "含液位计、流量计、PH计"},
            {"name": "安装费", "amount": capex_breakdown.get("equipment", 0) * 0.15, "remark": "含人工及辅材"},
            {"name": "设计费", "amount": capex_breakdown.get("equipment", 0) * 0.08, "remark": ""},
            {"name": "调试费", "amount": capex_breakdown.get("equipment", 0) * 0.03, "remark": ""},
            {"name": "运输费", "amount": capex_breakdown.get("equipment", 0) * 0.02, "remark": ""},
            {"name": "税金", "amount": capex_breakdown.get("equipment", 0) * 0.13, "remark": "13%"},
        ],
        total_capex=capex_breakdown.get("total_capex", capex_breakdown.get("equipment", 0) * 1.61),
        opex_items=opex_items_data,
        opex_unit_total=cost_data.get("unit_treatment_cost_cny_per_m3", 0),
        electrical_loads=[],
        total_power_usage=0,
    )

    if format == "docx":
        docx_gen = DocxReportGenerator()
        doc = docx_gen.generate(**render_kwargs)
        docx_gen.save(doc, output)
    else:
        md_gen = ReportGenerator()
        content = md_gen.generate(**render_kwargs)
        md_gen.save(content, output)

    console.print(f"\n[bold green]✅ 方案文档已导出: {output}[/]")
    console.print(f"   工作目录: {session_mgr._session_path(session_id)}")


# ─── 辅助命令 ──────────────────────────────────────

@app.command()
def new(
    project_name: str = typer.Argument(..., help="项目名称"),
    flow_rate: float = typer.Option(..., "--flow", "-q", help="设计水量 (m³/d)"),
    cod: float = typer.Option(0, "--cod", help="COD (mg/L)"),
    bod: float = typer.Option(0, "--bod", help="BOD (mg/L)"),
    ammonia: float = typer.Option(0, "--nh3", help="NH3-N (mg/L)"),
    tn: float = typer.Option(0, "--tn", help="TN (mg/L)"),
    tp: float = typer.Option(0, "--tp", help="TP (mg/L)"),
    ss: float = typer.Option(0, "--ss", help="SS (mg/L)"),
    standard: str = typer.Option("GB 18918 一级A", "--standard", "-s"),
    output: Optional[Path] = typer.Option(None, "--output", "-o"),
    info_template: bool = typer.Option(False, "--template", help="输出 YAML 模板"),
) -> None:
    """快速创建项目（命令行输参数方式）。推荐使用 'wtah design' 三输入模式。"""
    if info_template:
        console.print(ProjectInfoParser.template_yaml())
        return

    console.print(f"[bold green]创建项目: {project_name}[/]")

    project_id = project_name.replace(" ", "_").lower()
    import time
    session_id = f"{project_id}-{time.time():.0f}"

    projects_dir = output or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects_dir)
    state = session_mgr.create(session_id, project_id)

    water_quality = {
        "COD": cod, "BOD": bod, "NH3-N": ammonia,
        "TN": tn, "TP": tp, "SS": ss,
    }

    console.print(f"  会话ID: {session_id}")
    console.print(f"  设计水量: {flow_rate} m³/d")
    console.print(f"  排放标准: {standard}")

    table = Table(title="进水水质")
    table.add_column("指标", style="cyan")
    table.add_column("数值 (mg/L)", style="green")
    for k, v in water_quality.items():
        if v > 0:
            table.add_row(k, str(v))
    console.print(table)

    project_data = {
        "project_name": project_name, "project_id": project_id,
        "session_id": session_id, "flow_rate": flow_rate,
        "discharge_standard": standard, "water_quality": water_quality,
    }
    data_path = session_mgr._session_path(session_id) / "project.json"
    data_path.write_text(json.dumps(project_data, ensure_ascii=False, indent=2))

    console.print(f"  工作目录: {session_mgr._session_path(session_id)}")
    console.print(f"  下一步: wtah generate {session_id}")


@app.command()
def generate(
    session_id: str = typer.Argument(..., help="会话ID"),
    projects_dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
) -> None:
    """运行 Generator Agent 逐步实现设计。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects)
    state = session_mgr.wake(session_id)
    if state is None:
        console.print(f"[red]会话 {session_id} 不存在[/]")
        raise typer.Exit(1)

    console.print(f"[bold]Generator: Sprint {state.current_sprint + 1}[/]")
    data_path = session_mgr._session_path(session_id) / "project.json"
    project_data = json.loads(data_path.read_text())

    gen = GeneratorAgent(work_dir=session_mgr._session_path(session_id))
    gen_input = AgentInput(session_id=session_id, project_id=state.project_id, data=project_data)
    result = asyncio.run(gen.run(gen_input, session_mgr))
    console.print(result.content)


@app.command()
def evaluate(
    session_id: str = typer.Argument(..., help="会话ID"),
    projects_dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
) -> None:
    """运行 Evaluator Agent 验证设计结果。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects)
    state = session_mgr.wake(session_id)
    if state is None:
        console.print(f"[red]会话 {session_id} 不存在[/]")
        raise typer.Exit(1)

    data_path = session_mgr._session_path(session_id) / "project.json"
    project_data = json.loads(data_path.read_text())

    evaluator = EvaluatorAgent()
    eval_input = AgentInput(
        session_id=session_id, project_id=state.project_id,
        data={"calc_results": project_data.get("calc_results", []),
              "user_overrides": project_data.get("user_overrides", {})},
    )
    result = asyncio.run(evaluator.run(eval_input, session_mgr))
    console.print(result.content)


@app.command()
def review(
    session_id: str = typer.Argument(..., help="会话ID"),
    projects_dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
) -> None:
    """运行 Reviewer Agent 进行最终方案审查。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects)
    state = session_mgr.wake(session_id)
    if state is None:
        console.print(f"[red]会话 {session_id} 不存在[/]")
        raise typer.Exit(1)

    reviewer = ReviewerAgent()
    review_input = AgentInput(session_id=session_id, project_id=state.project_id, data={})
    result = asyncio.run(reviewer.run(review_input, session_mgr))
    console.print(result.content)


@app.command()
def status(
    session_id: Optional[str] = typer.Argument(None, help="会话ID (不指定则列出所有)"),
    projects_dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
) -> None:
    """查看项目状态。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects)

    if session_id:
        state = session_mgr.wake(session_id)
        if state is None:
            console.print(f"[red]会话 {session_id} 不存在[/]")
            return
        console.print(f"会话: {state.session_id}")
        console.print(f"项目: {state.project_id}")
        console.print(f"阶段: {state.current_phase}")
        console.print(f"Sprint: {state.current_sprint}/{state.total_sprints}")
        console.print(f"检查点: {len(state.checkpoints)}")
    else:
        if not projects.exists():
            console.print("[yellow]暂无项目[/]")
            return
        table = Table(title="所有项目")
        table.add_column("会话ID", style="cyan")
        table.add_column("项目", style="green")
        table.add_column("阶段")
        table.add_column("Sprint")
        for d in projects.iterdir():
            if d.is_dir():
                st = session_mgr.wake(d.name)
                if st:
                    table.add_row(
                        st.session_id[:30], st.project_id,
                        st.current_phase, str(st.current_sprint),
                    )
        console.print(table)


@app.command()
def export(
    session_id: str = typer.Argument(..., help="会话ID"),
    output: Path = typer.Option(..., "--output", "-o", help="输出文件路径"),
    projects_dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
    fmt: str = typer.Option("md", "--format", "-f", help="输出格式 (md/docx)"),
) -> None:
    """导出工艺设计方案文档。"""
    projects = projects_dir or DEFAULT_PROJECTS_DIR
    session_mgr = SessionManager(projects)
    state = session_mgr.wake(session_id)
    if state is None:
        console.print(f"[red]会话 {session_id} 不存在[/]")
        raise typer.Exit(1)

    data_path = session_mgr._session_path(session_id) / "project.json"
    project_data = json.loads(data_path.read_text())

    if fmt == "docx":
        docx_gen = DocxReportGenerator()
        doc = docx_gen.generate(
            project_name=project_data.get("project_name", ""),
            flow_rate=project_data.get("flow_rate", 0),
            discharge_standard=project_data.get("discharge_standard", ""),
            water_quality=project_data.get("water_quality", {}),
        )
        docx_gen.save(doc, output)
        console.print(f"[green]方案文档已导出: {output}[/]")
        return

    md_gen = ReportGenerator()
    content = md_gen.generate(
        project_name=project_data.get("project_name", ""),
        flow_rate=project_data.get("flow_rate", 0),
        discharge_standard=project_data.get("discharge_standard", ""),
        water_quality=project_data.get("water_quality", {}),
    )
    md_gen.save(content, output)
    console.print(f"[green]方案文档已导出: {output}[/]")


def main() -> None:
    app()


if __name__ == "__main__":
    app()
