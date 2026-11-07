import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LandingPage } from './LandingPage'
import * as client from '../api/client'

describe('LandingPage', () => {
  beforeEach(() => {
    vi.spyOn(client, 'getConfig').mockResolvedValue({
      exec_mode: 'docker',
      limits: {
        max_upload_size_bytes: 5242880,
        max_extracted_size_bytes: 15728640,
        max_files: 300,
        max_file_size_bytes: 1048576,
        max_nesting_depth: 10,
        allowed_extensions: ['.py', '.md', '.txt'],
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
      model_id: 'gemini-2.5-flash',
      base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/',
      version: '0.2.0',
      llm_configured: false,
      analysis_only: false,
      example_executes_tests: true,
      deployment_profile: 'development',
      upload_code_required: false,
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders title, status semantics, and upload form', async () => {
    render(<LandingPage onJobCreated={vi.fn()} onPrivacyPolicy={vi.fn()} />)

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Verify requirements against/i)
    expect(screen.getAllByText('Verified').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Failed').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Unverified').length).toBeGreaterThan(0)

    // Exec mode label removed from header - no debug label visible
  })

  it('triggers example job when clicking run example button', async () => {
    const user = userEvent.setup()
    const onJobCreated = vi.fn()
    const mockExample = vi.spyOn(client, 'createExampleJob').mockResolvedValue({
      job_id: 'mock-example-job-id',
      stage: 'completed',
      message: 'Example completed',
    })

    render(<LandingPage onJobCreated={onJobCreated} onPrivacyPolicy={vi.fn()} />)

    const exampleBtn = screen.getByRole('button', { name: /Run bundled orders_api example/i })
    await user.click(exampleBtn)

    expect(mockExample).toHaveBeenCalledTimes(1)
    await waitFor(() => {
      expect(onJobCreated).toHaveBeenCalledWith('mock-example-job-id')
    })
  })

  it('handles example job failure and shows alert', async () => {
    const user = userEvent.setup()
    vi.spyOn(client, 'createExampleJob').mockRejectedValue({
      status: 500,
      detail: 'Example pipeline failed to execute',
    })

    render(<LandingPage onJobCreated={vi.fn()} onPrivacyPolicy={vi.fn()} />)

    const exampleBtn = screen.getByRole('button', { name: /Run bundled orders_api example/i })
    await user.click(exampleBtn)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Example pipeline failed to execute')
    })
  })
})
