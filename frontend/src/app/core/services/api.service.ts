import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AssessmentRun, Finding, PageResponse } from '../models/persistence.model';

export interface HealthResponse {
  status: string;
  environment: string;
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiUrl;

  getHealth(): Observable<HealthResponse> {
    return this.http.get<HealthResponse>(`${this.baseUrl}/health`);
  }

  getRuns(pageSize = 100): Observable<PageResponse<AssessmentRun>> {
    return this.http.get<PageResponse<AssessmentRun>>(`${this.baseUrl}/runs`, { params: { page: 1, page_size: pageSize } });
  }

  getFindings(filters: Record<string, string | number | undefined> = {}): Observable<PageResponse<Finding>> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries({ page: 1, page_size: 20, ...filters })) if (value !== undefined && String(value) !== '') params = params.set(key, String(value));
    return this.http.get<PageResponse<Finding>>(`${this.baseUrl}/findings`, { params });
  }
  getFinding(id: string): Observable<Finding> { return this.http.get<Finding>(`${this.baseUrl}/findings/${encodeURIComponent(id)}`); }
}
