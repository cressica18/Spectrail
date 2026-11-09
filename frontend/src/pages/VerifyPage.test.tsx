import { render, screen, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { VerifyPage } from './VerifyPage'
import { RouterProvider } from '../router'
import * as client from '../api/client'

describe('VerifyPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(client, 'getConfig').mockResolvedValue({
      exec_mode: 'docker',
      limits: {
        max_upload_size_bytes: 5242880,
        max_extracted_size_bytes: 15728640,
        max_files: 300,
        max_file_size_bytes: 1048576,
        max_nesting_depth: 10,
        allowed_extensions: ['.py', '.md', '.txt', '.pdf'],
        max_requirements_size_bytes: 1048576,
        max_candidates_tests: 10,
        max_candidates_symbols: 10,
        max_candidates_docs: 5,
        max_total_retrieval_items: 20,
        max_snippet_lines: 60,
        max_llm_calls: 3,
        max_tokens_in: 8192,
        max_tokens_out: 4096,
        test_timeout_seconds: 30,
        max_job_duration_seconds: 120,
        docker_memory_limit: '512m',
        docker_cpus: '1.0',
        docker_pids_limit: 100,
        max_results_size_bytes: 10485760,
      },
      model_id: 'gemini-3.5-flash',
      base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/',
      version: '0.2.0',
      llm_configured: true,
      analysis_only: false,
      example_executes_tests: true,
      deployment_profile: 'development',
      upload_code_required: false,
    })
  })

  it('renders dual dropzone intake slots and submit button', async () => {
    render(
      <RouterProvider>
        <VerifyPage />
      </RouterProvider>
    )

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Verify Repository/i)
      expect(screen.getByText('Requirements Specification')).toBeInTheDocument()
      expect(screen.getByText('Repository ZIP Archive')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Start Forensic Verification/i })).toBeInTheDocument()
    })
  })
})

