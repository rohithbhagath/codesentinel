/* ─────────────────────────────────────────────
   DiffViewer – renders unified diff with syntax
   highlighting, inline comments, and line numbers
   ───────────────────────────────────────────── */
import { useState, useMemo } from 'react'
import { ChevronDown, ChevronRight, MessageSquare, FileCode2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { SeverityBadge } from '@/components/ui/Badge'
import type { Finding } from '@/api/types'

interface DiffHunk {
  header: string
  lines: { type: 'add' | 'remove' | 'context'; content: string; lineNo?: number }[]
}

interface DiffFile {
  filename: string
  language: string
  hunks: DiffHunk[]
}

interface DiffViewerProps {
  diffText?: string
  findings?: Finding[]
  onFalsePositive?: (finding: Finding) => void
}

// Simple diff parser that converts unified diff text into structured DiffFile[]
function parseDiff(text: string): DiffFile[] {
  if (!text) return []
  const files: DiffFile[] = []
  let current: DiffFile | null = null
  let currentHunk: DiffHunk | null = null
  let addLine = 0

  for (const line of text.split('\n')) {
    if (line.startsWith('--- ') || line.startsWith('+++ ')) {
      if (line.startsWith('+++ ')) {
        const filename = line.replace('+++ b/', '').replace('+++ ', '').trim()
        const ext = filename.split('.').pop() ?? ''
        current = { filename, language: ext, hunks: [] }
        files.push(current)
        currentHunk = null
      }
    } else if (line.startsWith('@@ ')) {
      const m = line.match(/@@ -\d+(?:,\d+)? \+(\d+)/)
      addLine = m ? parseInt(m[1], 10) : 0
      currentHunk = { header: line, lines: [] }
      current?.hunks.push(currentHunk)
    } else if (currentHunk) {
      if (line.startsWith('+')) {
        currentHunk.lines.push({ type: 'add', content: line.slice(1), lineNo: addLine++ })
      } else if (line.startsWith('-')) {
        currentHunk.lines.push({ type: 'remove', content: line.slice(1) })
      } else {
        currentHunk.lines.push({ type: 'context', content: line.slice(1), lineNo: addLine++ })
      }
    }
  }
  return files
}

// Demo diff when no real diff is provided
const DEMO_DIFF = `--- a/src/auth/token.py
+++ b/src/auth/token.py
@@ -12,8 +12,10 @@ import jwt

 def create_token(user_id: str) -> str:
-    secret = "hardcoded-secret-123"
-    return jwt.encode({"sub": user_id}, secret)
+    secret = os.getenv("JWT_SECRET")
+    if not secret:
+        raise ValueError("JWT_SECRET env var not set")
+    return jwt.encode({"sub": user_id, "exp": datetime.utcnow() + timedelta(hours=1)}, secret, algorithm="HS256")

--- a/src/db/queries.py
+++ b/src/db/queries.py
@@ -5,6 +5,7 @@ from database import db

 def get_user(username: str):
-    query = f"SELECT * FROM users WHERE username = '{username}'"
+    query = "SELECT * FROM users WHERE username = %s"
-    return db.execute(query)
+    return db.execute(query, (username,))
`

function FileDiff({
  file,
  findings,
  onFalsePositive,
}: {
  file: DiffFile
  findings: Finding[]
  onFalsePositive?: (finding: Finding) => void
}) {
  const [collapsed, setCollapsed] = useState(false)

  const findingsForFile = useMemo(
    () => findings.filter((f) => f.file_path?.includes(file.filename) || file.filename?.includes(f.file_path)),
    [findings, file.filename]
  )

  return (
    <div className="glass rounded-xl overflow-hidden mb-4 animate-fade-in">
      {/* File header */}
      <button
        onClick={() => setCollapsed(!collapsed)}
        className="w-full flex items-center gap-3 px-4 py-3 bg-slate-800/50 hover:bg-slate-800/80
                   border-b border-slate-700/60 transition-colors"
      >
        {collapsed ? (
          <ChevronRight className="w-4 h-4 text-slate-500 flex-shrink-0" />
        ) : (
          <ChevronDown className="w-4 h-4 text-slate-500 flex-shrink-0" />
        )}
        <FileCode2 className="w-4 h-4 text-brand-400 flex-shrink-0" />
        <span className="text-sm font-mono text-slate-200 flex-1 text-left truncate">{file.filename}</span>
        {findingsForFile.length > 0 && (
          <span className="flex items-center gap-1 text-xs text-orange-400">
            <MessageSquare className="w-3.5 h-3.5" />
            {findingsForFile.length} finding{findingsForFile.length !== 1 ? 's' : ''}
          </span>
        )}
        <span className="text-xs text-slate-500 font-mono">.{file.language}</span>
      </button>

      {!collapsed && (
        <>
          {/* Inline findings */}
          {findingsForFile.length > 0 && (
            <div className="divide-y divide-slate-800/60">
              {findingsForFile.map((finding) => (
                <div key={finding.id} className="px-4 py-3 bg-slate-900/60 flex items-start gap-3">
                  <SeverityBadge severity={finding.severity} />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-200">{finding.title}</p>
                    <p className="text-xs text-slate-400 mt-0.5">{finding.description}</p>
                    {finding.suggestion && (
                      <p className="text-xs text-brand-300 mt-1 font-mono bg-brand-500/5 rounded px-2 py-1">
                        💡 {finding.suggestion}
                      </p>
                    )}
                    <p className="text-xs text-slate-500 mt-1">
                      Line {finding.line_start}{finding.line_end && `–${finding.line_end}`} · {finding.agent_name}
                    </p>
                  </div>
                  {!finding.is_false_positive && onFalsePositive && (
                    <button
                      onClick={() => onFalsePositive(finding)}
                      className="text-xs text-slate-500 hover:text-yellow-400 transition-colors flex-shrink-0"
                      title="Mark as false positive"
                    >
                      FP
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Diff lines */}
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <tbody>
                {file.hunks.map((hunk, hi) => (
                  <>
                    <tr key={`hunk-${hi}`}>
                      <td colSpan={3} className="px-4 py-1 bg-brand-500/5 text-brand-400/70 text-xs">
                        {hunk.header}
                      </td>
                    </tr>
                    {hunk.lines.map((line, li) => (
                      <tr
                        key={`${hi}-${li}`}
                        className={cn(
                          'group',
                          line.type === 'add' && 'diff-added',
                          line.type === 'remove' && 'diff-removed',
                          line.type === 'context' && 'diff-context'
                        )}
                      >
                        <td className="w-10 px-3 py-0.5 text-right text-slate-600 select-none border-r border-slate-800/40">
                          {line.lineNo ?? ''}
                        </td>
                        <td className="w-6 px-2 py-0.5 text-center select-none text-slate-600">
                          {line.type === 'add' ? '+' : line.type === 'remove' ? '-' : ' '}
                        </td>
                        <td className="px-2 py-0.5 whitespace-pre text-slate-300">
                          {line.content}
                        </td>
                      </tr>
                    ))}
                  </>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

export function DiffViewer({ diffText, findings = [], onFalsePositive }: DiffViewerProps) {
  const files = useMemo(() => parseDiff(diffText ?? DEMO_DIFF), [diffText])

  if (files.length === 0) {
    return (
      <div className="glass rounded-xl p-8 text-center text-slate-500">
        <FileCode2 className="w-8 h-8 mx-auto mb-2 opacity-40" />
        <p className="text-sm">No diff available</p>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <p className="text-xs text-slate-500">
          {files.length} file{files.length !== 1 ? 's' : ''} changed
          {findings.length > 0 && ` · ${findings.length} finding${findings.length !== 1 ? 's' : ''}`}
        </p>
      </div>
      {files.map((file, i) => (
        <FileDiff
          key={i}
          file={file}
          findings={findings}
          onFalsePositive={onFalsePositive}
        />
      ))}
    </div>
  )
}
