import { Routes } from '@angular/router';
import { DashboardPage } from './features/dashboard/dashboard.page';
import { FindingsPage } from './features/findings/findings.page';
import { ReportsPage } from './features/reports/reports.page';
import { ScansPage } from './features/scans/scans.page';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  { path: 'dashboard', component: DashboardPage, title: 'Dashboard | AI Red-Team Lab' },
  { path: 'scans', component: ScansPage, title: 'Scan history | AI Red-Team Lab' },
  { path: 'findings', component: FindingsPage, title: 'Findings | AI Red-Team Lab' },
  { path: 'findings/:findingId', loadComponent: () => import('./features/findings/finding-detail.page').then((m) => m.FindingDetailPage), title: 'Finding detail | AI Red-Team Lab' },
  { path: 'reports', component: ReportsPage, title: 'Reports | AI Red-Team Lab' },
  { path: '**', redirectTo: 'dashboard' },
];
