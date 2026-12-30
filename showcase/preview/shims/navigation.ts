export const useRouter = () => ({ push: (href: string) => { window.location.hash = href; } });
