// Shared presentation tokens. Page color is the canvas; header color is a local
// context band. Reading, form and question surfaces stay white.
export class UiTheme {
  static readonly ink: string = '#26344B';
  static readonly muted: string = '#566577';
  static readonly surface: string = '#FFFFFF';
  static readonly action: string = '#365FC1';
  static readonly divider: string = '#DFE6EB';
  static readonly primaryHeight: number = 46;
  static readonly actionHeight: number = 44;
  static readonly actionRadius: number = 9;

  static page(role: string): string {
    if (role === 'today') { return '#F3F6FA'; }
    if (role === 'materials') { return '#F0F5F9'; }
    if (role === 'review') { return '#F2F7F3'; }
    if (role === 'study') { return '#F3F6F8'; }
    if (role === 'mock') { return '#F1F5FA'; }
    if (role === 'focus') { return '#F1F6F4'; }
    if (role === 'account') { return '#F5F5F2'; }
    if (role === 'companion') { return '#F0F6F7'; }
    if (role === 'records') { return '#F6F3F8'; }
    return '#F5F6F8';
  }

  static header(role: string): string {
    if (role === 'today') { return '#E3EBF7'; }
    if (role === 'materials') { return '#DFEDF8'; }
    if (role === 'review') { return '#DFEDE3'; }
    if (role === 'study') { return '#E4EDF5'; }
    if (role === 'mock') { return '#E1EAF7'; }
    if (role === 'focus') { return '#DDEBE5'; }
    if (role === 'account') { return '#E8EBE4'; }
    if (role === 'companion') { return '#DCECEF'; }
    if (role === 'records') { return '#ECE4F4'; }
    return '#E8EDF3';
  }
}
