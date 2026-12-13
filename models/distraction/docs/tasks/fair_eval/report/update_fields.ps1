# Refresh the Contents and page numbers with Word, then save a PDF next to the .docx.
param([string]$Docx)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
    $doc = $word.Documents.Open($Docx)
    foreach ($t in $doc.TablesOfContents) { $t.Update() }
    $doc.Fields.Update() | Out-Null
    foreach ($s in $doc.Sections) { foreach ($f in $s.Footers) { $f.Range.Fields.Update() | Out-Null } }
    $doc.Save()
    $pdf = [System.IO.Path]::ChangeExtension($Docx, ".pdf")
    $doc.ExportAsFixedFormat($pdf, 17)
    "pages: " + $doc.ComputeStatistics(2)
    $doc.Close()
} finally { $word.Quit() }
