from pathlib import Path

root = Path(__file__).resolve().parent

# 1. Upgrade the report editor route
route = root / "app" / "routes" / "reports.py"
code = route.read_text(encoding="utf-8")

code = code.replace(
    "current_year=datetime.now().year\n",
    "current_year=datetime.now().year,\n        current_month=datetime.now().month\n"
)

route.write_text(code, encoding="utf-8")

# 2. Build the rich report-writing workspace
template = r"""
{% extends "base.html" %}
{% block title %}Afyalink Report Writing Studio{% endblock %}

{% block content %}
<style>
.report-workspace {
    max-width: 1150px;
    margin: 25px auto;
    padding: 22px;
}
.report-header {
    background: linear-gradient(120deg,#102a43,#087e8b);
    color: white;
    padding: 28px;
    border-radius: 15px;
    margin-bottom: 22px;
}
.report-panel {
    background: white;
    padding: 25px;
    border-radius: 14px;
    box-shadow: 0 5px 25px rgba(0,0,0,.08);
    color: #243b53;
}
.report-toolbar {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    padding: 12px;
    background: #edf3f7;
    border: 1px solid #d9e2ec;
    border-radius: 9px 9px 0 0;
}
.report-toolbar button, .report-toolbar select {
    border: 1px solid #cbd5e1;
    background: white;
    color: #102a43;
    border-radius: 6px;
    padding: 8px 11px;
    cursor: pointer;
}
.report-toolbar button:hover {
    background: #d9f3f2;
}
#reportEditor {
    min-height: 520px;
    padding: 35px;
    border: 1px solid #cbd5e1;
    border-top: none;
    border-radius: 0 0 9px 9px;
    outline: none;
    background: white;
    color: #243b53;
    font-family: Arial, sans-serif;
    font-size: 15px;
    line-height: 1.8;
}
#reportEditor:focus {
    border-color: #087e8b;
    box-shadow: 0 0 0 2px rgba(8,126,139,.12);
}
.report-label {
    font-weight: 600;
    margin-bottom: 7px;
    display: block;
}
.report-field {
    width: 100%;
    padding: 12px;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    margin-bottom: 18px;
}
.report-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 20px;
}
.report-actions button, .report-actions a {
    padding: 11px 20px;
    border-radius: 7px;
    text-decoration: none;
}
@media(max-width:650px) {
    #reportEditor {padding:18px; min-height:400px;}
    .report-workspace {padding:10px;}
}
</style>

<div class="report-workspace">
    <div class="report-header">
        <h2>AFYALINK SERVICE MANAGER</h2>
        <h4>REPORT WRITING STUDIO</h4>
        <p>Prepare, format, save and export your service operations reports.</p>
    </div>

    <div class="report-panel">
        <form method="POST" id="reportForm">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

            <label class="report-label">Report Title</label>
            <input class="report-field" type="text" name="title"
                   required maxlength="200"
                   placeholder="Enter your report title"
                   value="{{ report.title if report else '' }}">

            <div class="row">
                <div class="col-md-6">
                    <label class="report-label">Reporting Month</label>
                    <select class="report-field" name="report_month" required>
                        {% for month in months %}
                        <option value="{{ loop.index }}"
                            {% if report and report.report_month == loop.index %}
                            selected
                            {% elif not report and loop.index == current_month %}
                            selected
                            {% endif %}>
                            {{ month }}
                        </option>
                        {% endfor %}
                    </select>
                </div>
                <div class="col-md-6">
                    <label class="report-label">Reporting Year</label>
                    <input class="report-field" type="number"
                           name="report_year" min="2000" max="2100"
                           value="{{ report.report_year if report else current_year }}"
                           required>
                </div>
            </div>

            <label class="report-label">Document Formatting Tools</label>

            <div class="report-toolbar">
                <button type="button" onclick="formatReport('bold')"><b>B</b></button>
                <button type="button" onclick="formatReport('italic')"><i>I</i></button>
                <button type="button" onclick="formatReport('underline')"><u>U</u></button>
                <button type="button" onclick="formatReport('insertUnorderedList')">• Bullets</button>
                <button type="button" onclick="formatReport('insertOrderedList')">1. Numbering</button>
                <button type="button" onclick="formatReport('justifyLeft')">Left</button>
                <button type="button" onclick="formatReport('justifyCenter')">Center</button>
                <button type="button" onclick="formatReport('justifyRight')">Right</button>

                <select onchange="formatHeading(this.value); this.selectedIndex=0">
                    <option value="">Text style</option>
                    <option value="P">Normal text</option>
                    <option value="H1">Heading 1</option>
                    <option value="H2">Heading 2</option>
                    <option value="H3">Heading 3</option>
                </select>

                <button type="button" onclick="formatReport('undo')">↶ Undo</button>
                <button type="button" onclick="formatReport('redo')">↷ Redo</button>
            </div>

            <div id="reportEditor" contenteditable="true"
                 spellcheck="true">
                {% if report %}
                    {{ report.content|safe }}
                {% else %}
                    <h2>MONTHLY SERVICE OPERATIONS REPORT</h2>
                    <p><b>Reporting Period:</b> Enter the month and year above.</p>
                    <h3>1. INTRODUCTION</h3>
                    <p>Write your introduction here...</p>
                    <h3>2. SERVICES PROVIDED</h3>
                    <p>Describe services handled during this period...</p>
                    <h3>3. CUSTOMER SUPPORT</h3>
                    <p>Describe customer assistance provided...</p>
                    <h3>4. CHALLENGES</h3>
                    <p>Describe challenges experienced...</p>
                    <h3>5. RECOMMENDATIONS</h3>
                    <p>Enter recommendations...</p>
                    <h3>6. CONCLUSION</h3>
                    <p>Write your conclusion here...</p>
                {% endif %}
            </div>

            <textarea name="content" id="reportContent" hidden></textarea>

            <div class="report-actions">
                <button type="submit" class="btn btn-primary">
                    Save Report
                </button>
                <a href="{{ url_for('reports.reports_home') }}"
                   class="btn btn-outline-secondary">
                    My Saved Reports
                </a>
                {% if report %}
                <a href="{{ url_for('reports.export_report', report_id=report.id, format='pdf') }}"
                   class="btn btn-danger">Download PDF</a>
                <a href="{{ url_for('reports.export_report', report_id=report.id, format='xlsx') }}"
                   class="btn btn-success">Download Excel</a>
                {% endif %}
            </div>
        </form>
    </div>
</div>

<script>
function formatReport(command) {
    document.getElementById('reportEditor').focus();
    document.execCommand(command, false, null);
}

function formatHeading(tag) {
    if (!tag) return;
    document.getElementById('reportEditor').focus();
    document.execCommand('formatBlock', false, tag);
}

document.getElementById('reportForm').addEventListener('submit', function() {
    document.getElementById('reportContent').value =
        document.getElementById('reportEditor').innerHTML;
});
</script>
{% endblock %}
"""

(root / "app" / "templates" / "report_editor.html").write_text(
    template.strip() + "\n", encoding="utf-8"
)

print("AFYALINK REPORT WRITING STUDIO UPGRADED.")
print("Formatting toolbar, document editor and export controls created.")
print("Existing reports and administrator accounts preserved.")
