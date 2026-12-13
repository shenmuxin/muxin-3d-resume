// 作品集数据（双语）。5 大板块 → 点击展开作品详情。
// 纯数据驱动：增删板块 / 作品只改本文件，Works.jsx 仅负责渲染。
//
// 板块字段：
//   id        唯一标识（用于 framer layoutId 共享元素动画）
//   no        编号 '01'…'05'
//   title     板块标题
//   tagline   索引行右侧一句话
//   items[]   扁平作品列表：{ name, meta?, tags?, link? }
//             点击 item 弹出全屏详情，可补充可选媒体/文案字段：
//             { image?, video?, year?, desc? }（缺省时媒体用占位、简介回退 meta/标签）
//   groups[]  分组作品（与 items 二选一）：{ heading, items: string[] }
//   awards[]  奖项 chip（可选）
//   footer    底部技术/备注一行（可选）

export interface WorkListItem {
  name: string
  meta?: string
  tags?: string[]
  link?: string
  slug?: string
}

export interface WorkGroup {
  heading: string
  items: string[]
}

export interface WorkSection {
  id: string
  no: string
  title: string
  tagline: string
  items?: WorkListItem[]
  groups?: WorkGroup[]
  awards?: string[]
  footer?: string
}

export interface WorksLang {
  title: string
  closeLabel: string
  openLabel: string
  hint: string
  awardsLabel: string
  visitLabel: string
  detailPlaceholder: string
  phImageLabel: string
  phButtonLabel: string
  countLabel: (n: number) => string
  sections: WorkSection[]
}

export const WORKS: Record<'zh' | 'en', WorksLang> = {
  zh: {
    title: 'Works',
    closeLabel: '返回',
    openLabel: '展开作品',
    hint: '继续下滑',
    awardsLabel: '获奖',
    visitLabel: '访问作品',
    detailPlaceholder: '你的作品介绍',
    phImageLabel: '图片 / 视频',
    phButtonLabel: '跳转按钮',
    countLabel: (n) => `${n} 件作品`,
    sections: [
      {
        id: 'chip',
        no: '01',
        title: '芯片与系统软件',
        tagline: 'HiSilicon · Ascend',
        items: [
          { name: 'Ascend 系列芯片', meta: 'HBM bringup' },
          { name: '内存子系统开发', meta: '软件开发' },
        ],
      },
      {
        id: 'robot',
        no: '02',
        title: '机器人与控制',
        tagline: 'Robocon · 实习',
        items: [
          { name: 'Robocon 机器马术赛', meta: '国家二等奖' },
          { name: 'TCL 工业研究院 · 机器人开发', meta: '实习' },
        ],
      },
      {
        id: 'web',
        no: '03',
        title: 'Web 与工具',
        tagline: '个人项目',
        items: [
          {
            name: '3D 个人简历',
            meta: 'React Three Fiber',
            link: 'https://shenmuxin.github.io/muxin-3d-resume/',
          },
        ],
      },
    ],
  },
  en: {
    title: 'Works',
    closeLabel: 'Back',
    openLabel: 'Explore',
    hint: 'Keep scrolling',
    awardsLabel: 'Awards',
    visitLabel: 'Visit site',
    detailPlaceholder: 'Your work description',
    phImageLabel: 'Image / Video',
    phButtonLabel: 'Link button',
    countLabel: (n) => `${n} works`,
    sections: [
      {
        id: 'chip',
        no: '01',
        title: 'Chip & System Software',
        tagline: 'HiSilicon · Ascend',
        items: [
          { name: 'Ascend series chips', meta: 'HBM bringup' },
          { name: 'Memory subsystem', meta: 'Software' },
        ],
      },
      {
        id: 'robot',
        no: '02',
        title: 'Robotics & Control',
        tagline: 'Robocon · Internships',
        items: [
          { name: 'Robocon Robot Equestrian', meta: '2nd Prize, National' },
          { name: 'TCL Research · Robotics', meta: 'Internship' },
        ],
      },
      {
        id: 'web',
        no: '03',
        title: 'Web & Tools',
        tagline: 'Side projects',
        items: [
          {
            name: '3D Résumé',
            meta: 'React Three Fiber',
            link: 'https://shenmuxin.github.io/muxin-3d-resume/',
          },
        ],
      },
    ],
  },
}

// 板块配图（横向画廊每张卡片左侧的整高封面）。放到 public/works/covers/ 下。
// 缺图时左栏用大编号渐变占位，放入图片后自动点亮。
// 暂无板块配图：画廊左栏回退为大编号渐变占位（放入 public/works/covers/<id>.jpg 后按 id 点亮）。
export const SECTION_COVERS: Record<string, string> = {}

// 统计一个板块的作品数（items 或 groups 求和），用于索引行 hover 显示
export function sectionCount(section: WorkSection): number {
  if (section.items) return section.items.length
  if (section.groups) return section.groups.reduce((n, g) => n + g.items.length, 0)
  return 0
}
