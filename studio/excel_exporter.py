# -*- coding: utf-8 -*-
"""
抖音视频文案与互动数据 Excel (.xlsx) 导出模块
生成包含「视频文案与数据明细」与「账号数据汇总」两个工作表的专业 Excel 报表。
"""

from __future__ import annotations

import time
import re
from pathlib import Path
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from douk_client import VideoItem


def export_to_excel(
    items: List[VideoItem],
    output_path: Path,
    sort_by_likes: bool = True,
) -> Path:
    """将采集并提取完文案的视频列表导出为格式美观的 Excel (.xlsx) 文件。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows = list(items)
    if sort_by_likes:
        rows.sort(key=lambda x: -1 if x.digg_count is None else x.digg_count, reverse=True)

    wb = Workbook()

    # ==========================================================
    # Sheet 1: 视频文案与数据明细
    # ==========================================================
    ws = wb.active
    ws.title = "视频文案与数据明细"
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "序号",
        "作品ID",
        "作者昵称",
        "发布时间",
        "视频标题",
        "视频口播文案",
        "点赞数",
        "评论数",
        "收藏数",
        "分享数",
        "时长",
        "类型",
        "作品链接",
        "文案提取状态",
        "发布文案（含话题）",
    ]
    col_widths = [8, 22, 16, 20, 36, 65, 13, 12, 12, 12, 10, 10, 34, 20, 50]

    header_fill = PatternFill(start_color="403A83", end_color="403A83", fill_type="solid")
    zebra_fill = PatternFill(start_color="F6F7FD", end_color="F6F7FD", fill_type="solid")
    header_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft YaHei", size=10, color="1F2937")
    link_font = Font(name="Microsoft YaHei", size=10, color="1155CC", underline="single")

    thin_side = Side(style="thin", color="D9E1F2")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.append(headers)
    ws.row_dimensions[1].height = 28
    for col_idx, width in enumerate(col_widths, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = cell_border
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    for idx, item in enumerate(rows, start=1):
        row_num = idx + 1
        values = [
            idx,
            item.aweme_id,
            item.nickname,
            item.create_time,
            item.title,
            item.transcript,
            item.digg_count,
            item.comment_count,
            item.collect_count,
            item.share_count,
            item.duration,
            item.work_type,
            item.share_url,
            item.transcript_status,
            item.desc,
        ]
        # Values supplied by a creator must never become executable spreadsheet formulas.
        values = [re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", v) if isinstance(v,str) else v for v in values]
        ws.append(values)
        for n, value in enumerate(values,1):
            if isinstance(value,str):
                ws.cell(row_num,n).data_type="s"
            for j in range(32767,len(value) if isinstance(value,str) else 0,32767):
                if "长文本续页" not in wb.sheetnames:
                    wb.create_sheet("长文本续页").append(["明细序号","字段","续段","内容"])
                    wb["长文本续页"].column_dimensions["D"].width=90
                tail=wb["长文本续页"]
                tail.append([idx,headers[n-1],j//32767,value[j:j+32767]])
                tail.cell(tail.max_row,4).data_type="s"

        is_even = idx % 2 == 0
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_num, column=col_idx)
            c.font = body_font
            c.border = cell_border
            if is_even:
                c.fill = zebra_fill

            if col_idx in (1, 11, 12, 14):
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx in (7, 8, 9, 10):
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "#,##0"
            elif col_idx == 13:
                c.alignment = Alignment(horizontal="left", vertical="center")
                if item.share_url.startswith("http"):
                    c.hyperlink = item.share_url
                    c.font = link_font
            elif col_idx in (5, 6, 15):
                c.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            else:
                c.alignment = Alignment(horizontal="left", vertical="center")

        # 按文案字数动态估算行高，防止文字遮挡
        text_len = max(len(item.title), len(item.transcript),len(item.desc))
        est_lines = max(2, min(14, (text_len // 34) + 1))
        ws.row_dimensions[row_num].height = max(24, est_lines * 16)

    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"

    # ==========================================================
    # Sheet 2: 账号数据汇总（动态 Excel 公式）
    # ==========================================================
    ws_sum = wb.create_sheet(title="账号数据汇总")
    ws_sum.views.sheetView[0].showGridLines = True

    last_row = max(2, len(rows) + 1)
    author_name = rows[0].nickname if rows and rows[0].nickname else "未知账号"
    export_time = time.strftime("%Y-%m-%d %H:%M:%S")

    ws_sum["A1"] = "抖音账号视频文案与数据汇总"
    ws_sum["A1"].font = Font(name="Microsoft YaHei", size=14, bold=True, color="403A83")
    ws_sum.merge_cells("A1:B1")
    ws_sum.row_dimensions[1].height = 30

    summary_rows = [
        ("账号昵称", author_name, "@"),
        ("导出时间", export_time, "@"),
        ("采集作品总数", f"=COUNTA('视频文案与数据明细'!A2:A{last_row})", "#,##0"),
        ("总点赞数", f"=SUM('视频文案与数据明细'!G2:G{last_row})", "#,##0"),
        ("平均点赞数", f"=IFERROR(AVERAGE('视频文案与数据明细'!G2:G{last_row}),0)", "#,##0.0"),
        ("单条最高点赞", f"=MAX('视频文案与数据明细'!G2:G{last_row})", "#,##0"),
        ("总评论数", f"=SUM('视频文案与数据明细'!H2:H{last_row})", "#,##0"),
        ("总收藏数", f"=SUM('视频文案与数据明细'!I2:I{last_row})", "#,##0"),
        ("总分享数", f"=SUM('视频文案与数据明细'!J2:J{last_row})", "#,##0"),
        (
            "文案成功提取条数",
            f"=COUNTIF('视频文案与数据明细'!N2:N{last_row},\"已完成\")",
            "#,##0",
        ),
    ]

    label_fill = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
    for offset, (label, formula_or_val, num_fmt) in enumerate(summary_rows, start=3):
        c1 = ws_sum.cell(row=offset, column=1, value=label)
        c2 = ws_sum.cell(row=offset, column=2, value=formula_or_val)
        c1.font = Font(name="Microsoft YaHei", size=10, bold=True, color="1F2937")
        c1.fill = label_fill
        c1.alignment = Alignment(horizontal="left", vertical="center")
        c1.border = cell_border

        if num_fmt=="@": c2.data_type="s"
        c2.font = body_font
        c2.alignment = Alignment(horizontal="right" if num_fmt != "@" else "left", vertical="center")
        c2.number_format = num_fmt
        c2.border = cell_border
        ws_sum.row_dimensions[offset].height = 24

    ws_sum.column_dimensions["A"].width = 24
    ws_sum.column_dimensions["B"].width = 30

    if rows and all(i.digg_count is None for i in rows):
        for n in range(6,12):
            ws_sum.cell(n,2).value = "无平台数据"
    wb.save(output_path)
    return output_path

