import { Component, DestroyRef, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap } from 'rxjs';
import { Finding } from '../../core/models/persistence.model';
import { ApiService } from '../../core/services/api.service';

@Component({
  standalone: true, imports: [RouterLink],
  template: `<section class="page"><a routerLink="/findings">← Back to findings</a>@if (loading) {<p role="status">Loading finding…</p>} @else if (error || !finding) {<div class="state" role="alert">Finding unavailable. <a routerLink="/findings">Return to findings</a></div>} @else {<p class="eyebrow">NORMALIZED FINDING</p><h1>{{ finding.title }}</h1><p>{{ finding.description }}</p><div class="grid"><div><h2>Finding information</h2><p>Severity: {{ finding.severity }}</p><p>Status: {{ finding.status }}</p><p>Category: {{ finding.category }}</p><p>Confidence: {{ finding.confidence }}</p><p>Schema version: {{ finding.schema_version }}</p></div><div><h2>Source provenance</h2><p>Tool: {{ finding.source_tool }}</p><p>Tool version: {{ finding.provenance?.source_tool_version || 'Unavailable' }}</p><p>Target: {{ finding.provenance?.target_identifier || 'Unavailable' }}</p><p>Model: {{ finding.provenance?.model_name || 'Unavailable' }}</p><p>Assessment run: {{ finding.assessment_run_id }}</p></div></div><div><h2>Taxonomy mapping</h2>@if (finding.taxonomy_mappings?.length) {@for (mapping of finding.taxonomy_mappings; track mapping.identifier) {<article class="mapping"><strong>{{ mapping.framework_name }} · {{ mapping.identifier }}</strong><span>Version: {{ mapping.framework_version }} · Confidence: {{ mapping.mapping_confidence }}</span><span>{{ mapping.rationale }}</span><small>Source: {{ mapping.provenance }}</small></article>}} @else {<p>No verified OWASP or MITRE ATLAS mapping is available for this finding.</p>}</div><div><h2>Remediation</h2><p>{{ finding.remediation || 'Unavailable' }}</p></div>}</section>`,
  styles: [`.page{padding:34px 36px;max-width:1100px}.eyebrow{color:#53708f;font-size:11px;letter-spacing:.12em;font-weight:700}h1{font-size:30px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:24px 0}.grid>div,.page>div{background:#fff;border:1px solid #e1e8ef;border-radius:10px;padding:20px}.mapping{display:grid;gap:6px;padding:12px 0;border-top:1px solid #edf0f3}.mapping span,.mapping small{color:#637187}.state{margin-top:25px;padding:20px;background:#fff;border:1px solid #e6b8b8}@media(max-width:700px){.page{padding:24px 18px}.grid{grid-template-columns:1fr}}`]
})
export class FindingDetailPage {
  private readonly api = inject(ApiService); private readonly route = inject(ActivatedRoute); private readonly destroyRef = inject(DestroyRef);
  finding: Finding | null = null; loading = true; error = false;
  constructor() { this.route.paramMap.pipe(switchMap((params) => this.api.getFinding(params.get('findingId') || '').pipe(catchError(() => { this.error = true; return of(null); }))), takeUntilDestroyed(this.destroyRef)).subscribe((finding) => { this.finding = finding; this.loading = false; }); }
}
