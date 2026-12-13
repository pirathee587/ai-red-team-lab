import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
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

  getFindings(pageSize = 100): Observable<PageResponse<Finding>> {
    return this.http.get<PageResponse<Finding>>(`${this.baseUrl}/findings`, { params: { page: 1, page_size: pageSize } });
  }
}
