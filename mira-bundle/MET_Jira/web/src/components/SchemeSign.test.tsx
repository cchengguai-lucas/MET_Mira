import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SchemeReviewNotice, SchemeConflictNotice } from './SchemeSign'

describe('scheme review notice', () => {
  it('highlights affected domains and interface changes for re-review', () => {
    render(
      <SchemeReviewNotice
        review={{
          changed: true,
          kind: 'scheme',
          reason: '方案有实质变化',
          affected_domains: ['electrical', 'software'],
          interface_changes: ['数字量输出由 NPN 改为 PNP', '串口波特率改为 115200'],
        }}
      />,
    )
    expect(screen.getByText('电气')).toBeInTheDocument()
    expect(screen.getByText('软件')).toBeInTheDocument()
    expect(screen.getByText('数字量输出由 NPN 改为 PNP')).toBeInTheDocument()
  })

  it('clearly blocks submission when the backend reports contradictory interfaces', () => {
    render(
      <SchemeConflictNotice
        conflicts={[
          { field: '接口电平', summary: '同时出现 NPN 与 PNP', values: ['NPN', 'PNP'] },
          { field: '通信参数', summary: '同时出现 9600 与 115200 波特率', values: [9600, 115200] },
        ]}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('方案说明存在互相矛盾的接口描述')
    expect(screen.getByText('接口电平')).toBeInTheDocument()
    expect(screen.getByText('同时出现 NPN 与 PNP')).toBeInTheDocument()
  })
})
