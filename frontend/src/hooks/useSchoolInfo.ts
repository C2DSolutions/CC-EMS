import { useEffect, useState } from 'react';
import settingsService from '@/services/settings.service';

/** The signed-in school's own details, for printed slips, letters and certificates. Blank when not filled in. */
export interface SchoolInfo { name: string; motto: string; contact: string }

export function toSchoolInfo(profile: any): SchoolInfo {
  const p = profile || {};
  return {
    name: p.name || p.institute_name || 'School',
    motto: p.targetLine || p.motto || '',
    contact: [p.phone, p.website, p.email].filter(Boolean).join(' | '),
  };
}

export function useSchoolInfo(): SchoolInfo {
  const [info, setInfo] = useState<SchoolInfo>(() => toSchoolInfo(settingsService.getLocalInstituteProfile()));
  useEffect(() => {
    let live = true;
    settingsService.getInstituteProfile()
      .then((res: any) => {
        const profile = res?.data?.profile || res?.data;
        if (live && profile) setInfo(toSchoolInfo(profile));
      })
      .catch(() => undefined);
    return () => { live = false; };
  }, []);
  return info;
}

/** For print windows built as an HTML string. */
export const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string));
