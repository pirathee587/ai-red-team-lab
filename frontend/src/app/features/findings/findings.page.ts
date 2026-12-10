import { Component } from '@angular/core';
import { PlaceholderStateComponent } from '../../shared/components/placeholder-state/placeholder-state.component';

@Component({
  standalone: true,
  imports: [PlaceholderStateComponent],
  template: `<section class="page"><p class="eyebrow">RESULTS</p><h1>Findings</h1><p class="intro">Security observations from completed test runs.</p><app-placeholder-state title="Findings will appear here" description="Finding records, evidence, and OWASP LLM / MITRE ATLAS mappings are planned for a later feature." icon="!" /></section>`,
  styles: [`.page { padding: 34px 36px; }.eyebrow { color: #53708f; font-size: 11px; letter-spacing: .12em; font-weight: 700; }h1 { margin: 8px 0; font-size: 30px; }.intro { color: #637187; }@media(max-width:700px){.page{padding:24px 18px}}`],
})
export class FindingsPage {}
