import { Component, DestroyRef, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, of } from 'rxjs';
import { Finding, Severity } from '../../core/models/persistence.model';
import { ApiService } from '../../core/services/api.service';
@Component({ standalone: true, imports: [FormsModule, RouterLink], templateUrl: './findings.page.html', styleUrl: './findings.page.css' })
export class FindingsPage {
  private readonly api = inject(ApiService); private readonly destroyRef = inject(DestroyRef);
  findings: Finding[] = []; loading = true; error = false; page = 1; pageSize = 20; total = 0;
  search = ''; severity = ''; status = ''; sourceTool = ''; category = ''; detectedAfter = ''; detectedBefore = '';
  readonly severities: Severity[] = ['critical', 'high', 'medium', 'low', 'informational'];
  constructor() { this.load(); }
  load(): void { this.loading = true; this.error = false; this.api.getFindings({ page: this.page, page_size: this.pageSize, severity: this.severity, status: this.status, source_tool: this.sourceTool, category: this.category, detected_after: this.detectedAfter || undefined, detected_before: this.detectedBefore || undefined }).pipe(catchError(() => { this.error = true; return of({ items: [], page: this.page, page_size: this.pageSize, total: 0 }); }), takeUntilDestroyed(this.destroyRef)).subscribe((response) => { this.findings = this.search ? response.items.filter((f) => `${f.title} ${f.description} ${f.category}`.toLowerCase().includes(this.search.toLowerCase())) : response.items; this.total = response.total; this.loading = false; }); }
  apply(): void { this.page = 1; if (this.detectedAfter && this.detectedBefore && this.detectedAfter > this.detectedBefore) { this.error = true; return; } this.load(); }
  clear(): void { this.search = this.severity = this.status = this.sourceTool = this.category = this.detectedAfter = this.detectedBefore = ''; this.apply(); }
  next(): void { if (this.page < Math.ceil(this.total / this.pageSize)) { this.page++; this.load(); } }
  previous(): void { if (this.page > 1) { this.page--; this.load(); } }
  formatDate(value: string): string { return new Date(value).toLocaleString(); }
  get totalPages(): number { return Math.ceil(this.total / this.pageSize); }
}
