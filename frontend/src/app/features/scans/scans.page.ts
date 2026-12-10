import { Component } from '@angular/core';
import { PlaceholderStateComponent } from '../../shared/components/placeholder-state/placeholder-state.component';

@Component({
  standalone: true,
  imports: [PlaceholderStateComponent],
  template: `<section class="page"><p class="eyebrow">TEST EXECUTION</p><h1>Scan history</h1><p class="intro">Review previous authorized security test runs.</p><app-placeholder-state title="No scan runs yet" description="Scan history and retest tracking will be added in a later feature." icon="↻" /></section>`,
  styles: [`.page { padding: 34px 36px; }.eyebrow { color: #53708f; font-size: 11px; letter-spacing: .12em; font-weight: 700; }h1 { margin: 8px 0; font-size: 30px; }.intro { color: #637187; }@media(max-width:700px){.page{padding:24px 18px}}`],
})
export class ScansPage {}
