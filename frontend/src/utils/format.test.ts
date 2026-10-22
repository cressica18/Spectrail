import { describe, expect, it } from 'vitest'
import {
  conditionStatusLabel,
  evidenceKindLabel,
  formatBytes,
  formatDate,
  lineRangeText,
  reasonLabel,
  stageLabel,
} from './format'

describe('format utilities', () => {
  it('formats bytes properly', () => {
    expect(formatBytes(500)).toBe('500 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(2 * 1024 * 1024)).toBe('2.0 MB')
  })

  it('maps reason codes to human labels', () => {
    expect(reasonLabel('UNV_NO_COVERING_TEST')).toBe('No covering test found')
    expect(reasonLabel('UNV_CONFLICTING_EVIDENCE')).toBe('Conflicting evidence')
    expect(reasonLabel('UNV_BUDGET_EXHAUSTED')).toBe('Investigation budget exhausted')
    expect(reasonLabel(null)).toBe('')
  })

  it('formats stage labels', () => {
    expect(stageLabel('uploaded')).toBe('Uploaded')
    expect(stageLabel('running_tests')).toBe('Running tests')
    expect(stageLabel('completed')).toBe('Completed')
  })

  it('formats condition statuses', () => {
    expect(conditionStatusLabel('PASSED')).toBe('Passed')
    expect(conditionStatusLabel('FAILED')).toBe('Failed')
    expect(conditionStatusLabel('CONFLICT')).toBe('Conflicting evidence')
    expect(conditionStatusLabel('UNRESOLVED')).toBe('Unresolved')
  })

  it('formats line ranges', () => {
    expect(lineRangeText(null, null)).toBe('')
    expect(lineRangeText(10, null)).toBe('L10')
    expect(lineRangeText(10, 10)).toBe('L10')
    expect(lineRangeText(10, 25)).toBe('L10–25')
  })

  it('formats evidence kinds', () => {
    expect(evidenceKindLabel('symbol')).toBe('Symbol')
    expect(evidenceKindLabel('test')).toBe('Test')
    expect(evidenceKindLabel('doc')).toBe('Doc')
    expect(evidenceKindLabel('file')).toBe('File')
  })

  it('formats dates safely', () => {
    const formatted = formatDate('2026-10-22T20:35:09Z')
    expect(formatted).toBeTruthy()
    expect(formatDate('invalid-date')).toBe('invalid-date')
  })
})
