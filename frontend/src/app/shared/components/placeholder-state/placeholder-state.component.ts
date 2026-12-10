import { Component, input } from '@angular/core';

@Component({
  selector: 'app-placeholder-state',
  standalone: true,
  template: `
    <section class="placeholder">
      <div class="icon" aria-hidden="true">{{ icon() }}</div>
      <h2>{{ title() }}</h2>
      <p>{{ description() }}</p>
      <span>Foundation placeholder</span>
    </section>
  `,
  styles: [`
    .placeholder { margin-top: 28px; padding: 42px; background: white; border: 1px solid #e3e8ef; border-radius: 12px; text-align: center; }
    .icon { margin: 0 auto 18px; width: 48px; height: 48px; display: grid; place-items: center; border-radius: 12px; background: #edf3f9; color: #375575; font-size: 22px; }
    h2 { margin: 0 0 10px; font-size: 20px; }
    p { margin: 0 auto 22px; max-width: 540px; color: #637187; line-height: 1.6; }
    span { color: #526780; background: #f1f5f9; border-radius: 99px; padding: 7px 11px; font-size: 12px; }
  `],
})
export class PlaceholderStateComponent {
  readonly title = input.required<string>();
  readonly description = input.required<string>();
  readonly icon = input('◇');
}
