# 시험 원고를 Word로 만든다: spec.json → DOCX + PDF + oracle.json (make_manuscript.py 가 부름).
# oracle: 블록마다 Word가 잰 시작·끝 쪽, 블록 안에서 쪽이 바뀌는 낱말, 각주 참조 쪽, 전체 쪽 수.
param([string]$Spec, [string]$OutDir, [string]$Name)
$ErrorActionPreference = "Stop"
$log = Join-Path $OutDir "$Name.log"
function Log($t) { Add-Content -LiteralPath $log -Value "$(Get-Date -Format HH:mm:ss) $t" -Encoding UTF8 }
Set-Content -LiteralPath $log -Value "" -Encoding UTF8
$items = Get-Content -LiteralPath $Spec -Raw -Encoding UTF8 | ConvertFrom-Json

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Add()
    $doc.ActiveWindow.View.Type = 3                       # 인쇄 모양
    $ps = $doc.PageSetup
    $ps.PageWidth = 612; $ps.PageHeight = 792             # Letter
    $ps.TopMargin = 72; $ps.BottomMargin = 72; $ps.LeftMargin = 72; $ps.RightMargin = 72
    $normal = $doc.Styles.Item([ref][object]-1)                # wdStyleNormal
    $normal.Font.Name = "Times New Roman"; $normal.Font.Size = 12
    $normal.ParagraphFormat.LineSpacingRule = 1           # 1.5줄
    $normal.ParagraphFormat.SpaceAfter = 6
    $doc.Sections.Item(1).Headers.Item(1).Range.Text = "Test manuscript - Serbia factory blasts"
    [void]$doc.Sections.Item(1).Footers.Item(1).PageNumbers.Add(1, $true)

    $sel = $word.Selection
    $marks = @()        # [블록 번호, 시작, 끝]
    $notes = @()

    function Set-Para($style, $indent, $align) {
        $sel.Range.Style = [int]$style
        $sel.ParagraphFormat.FirstLineIndent = $indent
        $sel.ParagraphFormat.LeftIndent = 0
        $sel.ParagraphFormat.Alignment = $align
    }
    function Go-End { $doc.Content.Select(); $sel.EndKey(6) | Out-Null }

    for ($i = 0; $i -lt $items.Count; $i++) {
        $it = $items[$i]
        Log "item $i $($it.kind)"
        Go-End
        $start = $sel.Start
        switch ($it.kind) {
            "title"   { Set-Para -63 0 1; $sel.TypeText($it.text) }
            "heading" { Set-Para -3 0 0; $sel.TypeText($it.text) }
            "break"   { Set-Para -1 0 1; $sel.TypeText($it.text) }
            "para" {
                Set-Para -1 ($(if ($it.indent) { 36 } else { 0 })) 0
                if ($it.note) {
                    $k = $it.text.IndexOf($it.note.after) + $it.note.after.Length
                    $sel.TypeText($it.text.Substring(0, $k))
                    $fn = $doc.Footnotes.Add($sel.Range, $it.note.mark)
                    $fn.Range.Text = ($it.note.paras -join "`r")
                    $notes += , @($i, $fn)
                    Go-End
                    $sel.TypeText($it.text.Substring($k))
                } else { $sel.TypeText($it.text) }
            }
            "list" {
                Set-Para -49 0 0
                for ($j = 0; $j -lt $it.items.Count; $j++) {
                    $sel.TypeText($it.items[$j])
                    if ($j -lt $it.items.Count - 1) { $sel.TypeParagraph() }
                }
            }
            "table" {
                Set-Para -1 0 0
                $rows = $it.rows
                $t = $doc.Tables.Add($sel.Range, $rows.Count, $rows[0].Count)
                $t.Borders.Enable = $true
                for ($r = 0; $r -lt $rows.Count; $r++) {
                    for ($c = 0; $c -lt $rows[$r].Count; $c++) { $t.Cell($r + 1, $c + 1).Range.Text = $rows[$r][$c] }
                }
                $tableEnd = $t.Range.End
                Go-End
            }
        }
        $end = $(if ($it.kind -eq "table") { $tableEnd } else { $sel.Start })
        $marks += , @($i, $start, $end)
        if ($i -lt $items.Count - 1) { $sel.TypeParagraph() }   # 끝에 빈 문단(빈 쪽)을 남기지 않음
    }
    $doc.Repaginate()
    Log "repaginated"

    function Page-At($pos) { $doc.Range($pos, $pos).Information(3) }   # wdActiveEndPageNumber
    $blocks = @()
    foreach ($m in $marks) {
        $s, $e = $m[1], $m[2]
        $first = Page-At $s
        $last = Page-At ([Math]::Max($s, $e - 1))
        $splits = @()
        if ($last -gt $first) {
            $cur = $first; $lo = $s
            while ($cur -lt $last) {
                $a = $lo; $b = $e                              # 쪽이 cur보다 큰 첫 자리를 이분 탐색
                while ($a -lt $b) { $mid = [int][Math]::Floor(($a + $b) / 2); if ((Page-At $mid) -gt $cur) { $b = $mid } else { $a = $mid + 1 } }
                $w = $a
                for ($k = 0; $k -lt 40 -and $w -gt $s; $k++) {   # 낱말 첫머리로
                    if ($doc.Range($w - 1, $w).Text -match '\s') { break }; $w--
                }
                $p = Page-At $a
                $splits += [ordered]@{ page = $p; rest = $doc.Range($w, $e).Text }
                $cur = $p; $lo = $a
                Log "  block $($m[0]) split -> page $p"
            }
        }
        $blocks += [ordered]@{ index = $m[0]; first = $first; last = $last
                               text = $doc.Range($s, $e).Text; splits = $splits }
    }
    $noteOut = @()
    foreach ($n in $notes) {
        $noteOut += [ordered]@{ block = $n[0]; mark = $n[1].Reference.Text; page = $n[1].Reference.Information(3) }
    }
    Log "oracle done"
    # Word COM 저장이 한글·빈칸 경로에서 멈추는 일이 있어 영문 임시 폴더에 저장한 뒤 옮긴다
    $tmp = Join-Path $env:TEMP ("ms_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    $doc.SaveAs2([ref](Join-Path $tmp "m.docx"), [ref]16)
    Log "saved docx"
    $doc.SaveAs2([ref](Join-Path $tmp "m.pdf"), [ref]17)          # wdFormatPDF
    Log "exported pdf"
    Copy-Item (Join-Path $tmp "m.docx") (Join-Path $OutDir "$Name.docx") -Force
    Copy-Item (Join-Path $tmp "m.pdf") (Join-Path $OutDir "$Name.pdf") -Force
    $oracle = [ordered]@{
        pages = $doc.ComputeStatistics(2)
        header = $doc.Sections.Item(1).Headers.Item(1).Range.Text.Trim()
        blocks = $blocks; notes = $noteOut
    }
    $oracle | ConvertTo-Json -Depth 6 | Out-File -LiteralPath (Join-Path $OutDir "$Name.oracle.json") -Encoding utf8
    $doc.Close(0)
}
finally {
    $word.Quit()
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
