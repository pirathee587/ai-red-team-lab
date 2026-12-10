import { Component } from '@angular/core';
import { PlaceholderStateComponent } from '../../shared/components/placeholder-state/placeholder-state.component';

@Component({
  standalone: true,
  imports: [PlaceholderStateComponent],
  template: `<section class="page"><p class="eyebrow">OVERVIEW</p><h1>Security dashboard</h1><p class="intro">A starting point for authorized testing of the Northwind Retail chatbot.</p><app-placeholder-state title="Your lab is ready to grow" description="Scan summaries, coverage, and recent activity will appear here as features are added." icon="⌂" /></section>`,
  styles: [`.page { padding: 34px 36px; }.eyebrow { color: #53708f; font-size: 11px; letter-spacing: .12em; font-weight: 700; }h1 { margin: 8px 0; font-size: 30px; }.intro { color: #637187; }@media(max-width:700px){.page{padding:24px 18px}}`],
})
export class DashboardPage {}
