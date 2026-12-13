import { TitleCasePipe } from '@angular/common';
import { Component, DestroyRef, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { forkJoin, of } from 'rxjs';
import { catchError } from 'rxjs/operators';
import { AssessmentRun, Finding, Severity } from '../../core/models/persistence.model';
import { ApiService } from '../../core/services/api.service';
type DashboardState = 'loading' | 'ready' | 'empty' | 'error';
@Component({ standalone: true, selector: 'app-dashboard', imports: [TitleCasePipe], templateUrl: './dashboard.page.html', styleUrl: './dashboard.page.css' })
export class DashboardPage {
  private readonly api = inject(ApiService); private readonly destroyRef = inject(DestroyRef);
  state: DashboardState = 'loading'; runs: AssessmentRun[] = []; findings: Finding[] = []; runsError = false; findingsError = false;
  readonly severities: Severity[] = ['critical', 'high', 'medium', 'low', 'informational'];
  constructor() { this.load(); }
  load(): void { this.state = 'loading'; this.runsError = false; this.findingsError = false;
    forkJoin({ runs: this.api.getRuns().pipe(catchError(() => { this.runsError = true; return of({ items: [], page: 1, page_size: 100, total: 0 }); })), findings: this.api.getFindings().pipe(catchError(() => { this.findingsError = true; return of({ items: [], page: 1, page_size: 100, total: 0 }); })) }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe(({ runs, findings }) => { this.runs = runs.items; this.findings = findings.items; this.state = this.runsError && this.findingsError ? 'error' : (this.runs.length || this.findings.length ? 'ready' : 'empty'); }); }
  countStatus(status: string): number { return this.runs.filter((run) => run.status === status).length; }
  countSeverity(severity: Severity): number { return this.findings.filter((finding) => finding.severity === severity).length; }
  display(value: string | null | undefined): string { return value?.trim() || 'Unavailable'; }
  formatDate(value: string | null): string { return value ? new Date(value).toLocaleString() : 'Unavailable'; }
}
