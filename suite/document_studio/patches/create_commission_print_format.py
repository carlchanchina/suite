# Copyright (c) 2026, Suite contributors
# See license.txt

"""Install the commission form's print format.

A commission form ("委托单") had no print format at all, so a lab could generate
a contract but had nothing to print for the customer to sign and return. The
format is created as a site record rather than a fixture: fixtures are reserved
for fields and roles that must exist before any data, while this is a document
template a site may legitimately edit afterwards.
"""

import frappe

PRINT_FORMAT_NAME = "检测委托单"
DOC_TYPE = "Test Request"

FORMAT_HTML = """
<style>
  .ds-cf { font-family: "Songti SC", "SimSun", serif; font-size: 12px; color: #111; line-height: 1.5; }
  .ds-cf h1 { font-size: 20px; text-align: center; letter-spacing: 6px; margin: 0 0 2px; }
  .ds-cf .sub { text-align: center; font-size: 11px; color: #555; margin-bottom: 14px; }
  .ds-cf table { width: 100%; border-collapse: collapse; margin-bottom: 10px; }
  .ds-cf th, .ds-cf td { border: 1px solid #999; padding: 5px 6px; vertical-align: top; }
  .ds-cf th { background: #f2f2f2; font-weight: 600; text-align: left; }
  .ds-cf .k { width: 15%; background: #f7f7f7; font-weight: 600; }
  .ds-cf .section { font-weight: 600; margin: 12px 0 6px; }
  .ds-cf .sign { width: 100%; margin-top: 22px; }
  .ds-cf .sign td { border: none; padding: 26px 8px 0; width: 50%; }
</style>

<div class="ds-cf">
  <h1>检 测 委 托 单</h1>
  <div class="sub">
    {% if doc.get("execution_company") %}{{ doc.get("execution_company") }} · {% endif %}受理编号 {{ doc.name }}
  </div>

  <table>
    <tr>
      <td class="k">委托单位</td>
      <td colspan="3">{{ doc.get("customer_display_name") or doc.get("customer") or "" }}</td>
    </tr>
    <tr>
      <td class="k">委托日期</td>
      <td>{{ doc.get("request_date") or "" }}</td>
      <td class="k">要求完成日期</td>
      <td>{{ doc.get("delivery_date") or "" }}</td>
    </tr>
    <tr>
      <td class="k">联系人</td>
      <td>{{ doc.get("contact_person") or "" }}</td>
      <td class="k">联系电话</td>
      <td>{{ doc.get("contact_phone") or "" }}</td>
    </tr>
    <tr>
      <td class="k">联系邮箱</td>
      <td>{{ doc.get("contact_email") or "" }}</td>
      <td class="k">报告份数</td>
      <td>{{ doc.get("report_copies") or "" }}</td>
    </tr>
    <tr>
      <td class="k">委托方地址</td>
      <td colspan="3">{{ doc.get("applicant_address") or "" }}</td>
    </tr>
    {% if doc.get("test_purpose") or doc.get("fixture_required") %}
    <tr>
      <td class="k">检测目的</td>
      <td>{{ doc.get("test_purpose") or "" }}</td>
      <td class="k">是否需要夹具</td>
      <td>{{ doc.get("fixture_required") or "" }}</td>
    </tr>
    {% endif %}
  </table>

  <div class="section">一、委托样品</div>
  <table>
    <thead>
      <tr>
        <th style="width:5%">序号</th>
        <th style="width:16%">样品编号</th>
        <th style="width:16%">客户样品编号</th>
        <th style="width:23%">产品名称</th>
        <th style="width:14%">型号</th>
        <th style="width:10%">数量</th>
        <th>备注</th>
      </tr>
    </thead>
    <tbody>
      {% for row in doc.get("samples") or [] %}
      <tr>
        <td>{{ loop.index }}</td>
        <td>{{ row.get("sample_code") or "" }}</td>
        <td>{{ row.get("customer_sample_code") or "" }}</td>
        <td>{{ row.get("product_name") or "" }}</td>
        <td>{{ row.get("model") or "" }}</td>
        <td>{{ row.get("quantity") if row.get("quantity") is not none else "" }}</td>
        <td>{{ row.get("notes") or "" }}</td>
      </tr>
      {% else %}
      <tr><td colspan="7">未登记样品</td></tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="section">二、检测项目</div>
  <table>
    <thead>
      <tr>
        <th style="width:5%">序号</th>
        <th style="width:24%">检测项目</th>
        <th style="width:18%">检测对象</th>
        <th style="width:28%">检测依据</th>
        <th>测试条件及附加要求</th>
      </tr>
    </thead>
    <tbody>
      {% for row in doc.get("items") or [] %}
      <tr>
        <td>{{ loop.index }}</td>
        <td>
          {%- if row.get("test_project") -%}
            {{ frappe.db.get_value("Test Project", row.get("test_project"), "project_name") or row.get("test_project") }}
          {%- endif -%}
        </td>
        <td>
          {%- if row.get("test_object") -%}
            {{ frappe.db.get_value("Test Object", row.get("test_object"), "object_name") or row.get("test_object") }}
          {%- endif -%}
        </td>
        <td>
          {%- if row.get("standard") -%}
            {{ frappe.db.get_value("Test Standard", row.get("standard"), "full_name") or row.get("standard") }}
          {%- endif -%}
        </td>
        <td>{{ row.get("test_condition") or "" }}</td>
      </tr>
      {% else %}
      <tr><td colspan="5">未登记检测项目</td></tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="section">三、委托约定</div>
  <table>
    <tr>
      <td class="k">结果判定</td>
      <td>{{ doc.get("result_judgment") or "—" }}</td>
      <td class="k">判定依据</td>
      <td>{{ doc.get("judgment_basis") or "—" }}</td>
    </tr>
    <tr>
      <td class="k">分包检测</td>
      <td>{{ doc.get("subcontract_consent") or "—" }}</td>
      <td class="k">检后样品处理</td>
      <td>{{ doc.get("sample_return") or "—" }}</td>
    </tr>
    <tr>
      <td class="k">样品处理说明</td>
      <td colspan="3">{{ doc.get("sample_handling_notes") or "" }}</td>
    </tr>
    <tr>
      <td class="k">报告特殊要求</td>
      <td colspan="3">{{ doc.get("report_requirements") or "" }}</td>
    </tr>
    <tr>
      <td class="k">备注</td>
      <td colspan="3">{{ doc.get("notes") or "" }}</td>
    </tr>
  </table>

  <p style="font-size:11px;color:#444;margin-top:10px">
    本委托单经双方确认后生效。委托方确认所填样品信息、检测项目及依据无误；
    实验室按本单约定完成检测并出具报告。检测结果仅对来样负责。
  </p>

  <table class="sign">
    <tr>
      <td>委托方（签字／盖章）：</td>
      <td>受理人（签字）：</td>
    </tr>
    <tr>
      <td>日期：</td>
      <td>日期：</td>
    </tr>
  </table>
</div>
"""


def execute():
    if frappe.db.exists("Print Format", PRINT_FORMAT_NAME):
        return
    if not frappe.db.exists("DocType", DOC_TYPE):
        # Reli LIMS is not installed on this site; nothing to attach the format
        # to. A later migrate on a site that has it will run this again.
        return
    frappe.get_doc(
        {
            "doctype": "Print Format",
            "name": PRINT_FORMAT_NAME,
            "doc_type": DOC_TYPE,
            "print_format_type": "Jinja",
            "standard": "No",
            "disabled": 0,
            "html": FORMAT_HTML,
            "margin_top": 12,
            "margin_bottom": 12,
            "margin_left": 12,
            "margin_right": 12,
            "page_size": "A4",
        }
    ).insert(ignore_permissions=True)
