import { motion } from 'framer-motion'
import { ZooopLogo } from './ZooopLogo'
import { SOCIAL_ICONS } from './SocialIcons'
import { FOCUS_POINTS } from '../data/focusPoints'

// 履历数据（双语）。英文为译稿，可按需润色。
interface ResumeGroup {
  heading?: string
  logo?: string
  logoImg?: string
  sub?: string
  link?: string
  items?: string[]
  links?: { id: string; label: string; href: string }[]
}
interface ResumeEntry {
  period: string
  place: string
  role?: string
  logo?: { src: string; alt: string }
  points?: string[]
  groups?: ResumeGroup[]
}
const RESUME: Record<'en' | 'zh', { title: string; entries: ResumeEntry[] }> = {
  en: {
    title: 'Résumé',
    entries: [
      {
        period: '2018 – 2022',
        place: 'Northeastern University',
        role: 'B.S. in Automation',
        logo: { src: `${import.meta.env.BASE_URL}images/neu.png`, alt: 'NEU' },
        points: [
          '2nd Prize, 20th Robocon (Robot Equestrian)',
          'National Endeavor Scholarship (2019, 2020, 2021)',
          'Provincial Grand Prize, Extracurricular Academic & Tech Works (2019)',
        ],
      },
      {
        period: '2022 – 2025',
        place: 'Harbin Institute of Technology, Shenzhen',
        role: 'M.S. in Control Science and Engineering',
        logo: { src: `${import.meta.env.BASE_URL}images/hit.png`, alt: 'HIT' },
        points: [
          'Innovation & Entrepreneurship Scholarship (top tier)',
          'Software intern, Huawei ICT · IoT Network Development',
          'Robotics intern, TCL Industry Research Institute · AI Design Center',
        ],
      },
      {
        period: '2025 – Now',
        place: 'HiSilicon · Huawei',
        role: 'Software Engineer',
        logo: { src: `${import.meta.env.BASE_URL}images/hisilicon.png`, alt: 'HiSilicon' },
        points: [
          'Ascend series chips',
          'HBM bringup · memory subsystem development',
        ],
      },
      {
        period: '2025 – Now',
        place: 'Tech Writing & Open Source',
        role: 'Ongoing',
        points: ['Technical notes and open-source practice'],
      },
      {
        period: '2026 – Now',
        place: 'Personal Projects',
        role: 'Independent development',
        points: ['More projects coming soon'],
      },
    ],
  },
  zh: {
    title: 'Résumé',
    entries: [
      {
        period: '2018 – 2022',
        place: '东北大学',
        role: '自动化 · 本科',
        logo: { src: `${import.meta.env.BASE_URL}images/neu.png`, alt: 'NEU' },
        points: [
          '第20届Robocon机器马术赛国二等奖',
          '国家励志奖学金（2019，2020，2021）',
          '2019年大学生课外学术科技作品竞赛省特等奖',
          '第9届全国大学生电子商务“创新、创意及创业”挑战赛省三等奖',
          '东北大学第十届“东软杯”大学生课外学术科技作品竞赛校二等奖',
        ],
      },
      {
        period: '2022 – 2025',
        place: '哈尔滨工业大学 · 深圳',
        role: '控制科学与工程，硕士',
        logo: { src: `${import.meta.env.BASE_URL}images/hit.png`, alt: 'HIT' },
        points: [
          '创新创业奖学金，特等学金',
          '华为ICT数据通信产品线｜物联网络开发部，软件开发实习生',
          'TCL工业研究院｜AI联合设计中心，机器人开发实习生',
        ],
      },
      {
        period: '2025 – 至今',
        place: '华为海思半导体业务部 · HiSilicon',
        role: '软件工程师',
        logo: { src: `${import.meta.env.BASE_URL}images/hisilicon.png`, alt: '海思' },
        points: [
          'Ascend系列芯片',
          '负责：HBM bringup，内存子系统开发',
        ],
      },
      {
        period: '2025 – 至今',
        place: '技术分享',
        role: '博客 / 开源 · 持续更新',
        points: ['技术笔记与开源实践'],
      },
      {
        period: '2026 – 至今',
        place: '个人项目',
        role: '独立开发',
        points: ['更多项目即将上线'],
      },
    ],
  },
}

// 履历条目依次对应 glb 里的聚焦锚点（相机停靠点），顺序须与 entries 一致。
// 名单是唯一真源，见 data/focusPoints.ts（Scene.tsx 也从那里取）。
const POINT_ORDER = FOCUS_POINTS

const EASE = [0.22, 1, 0.36, 1]
const containerV = {
  hidden: {},
  show: { transition: { staggerChildren: 0.09, delayChildren: 0.04 } },
}
const itemV = {
  hidden: { opacity: 0, y: 26 },
  show: { opacity: 1, y: 0, transition: { duration: 0.75, ease: EASE } },
}

function Group({ group }: { group: ResumeGroup }) {
  const heading =
    group.logo === 'zooop' ? (
      <a
        className="zooop-logo-link"
        href={group.link}
        target="_blank"
        rel="noopener noreferrer"
        aria-label="ZOOOP"
      >
        <ZooopLogo className="zooop-logo" animated />
      </a>
    ) : group.link ? (
      <a className="about-link" href={group.link} target="_blank" rel="noopener noreferrer">
        {group.heading}
      </a>
    ) : (
      <span>{group.heading}</span>
    )

  return (
    <motion.div className="tl-group" variants={itemV}>
      <div className="tl-group-head">
        {group.logoImg && (
          <span className="tl-group-logo">
            <img src={group.logoImg} alt={group.heading || ''} loading="lazy" />
          </span>
        )}
        {heading}
        {group.sub && <span className="tl-group-sub">{group.sub}</span>}
      </div>
      {group.items && (
        <ul className="tl-points">
          {group.items.map((it, i) => (
            <li key={i}>{it}</li>
          ))}
        </ul>
      )}
      {group.links && (
        <div className="tl-logos">
          {group.links.map((l) => {
            const Icon = SOCIAL_ICONS[l.id as keyof typeof SOCIAL_ICONS]
            return (
              <a
                key={l.id}
                className="tl-logo"
                href={l.href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={l.label}
                title={l.label}
              >
                <Icon />
              </a>
            )
          })}
        </div>
      )}
    </motion.div>
  )
}

function Entry({ entry, index }: { entry: ResumeEntry; index: number }) {
  return (
    <motion.div
      className="tl-entry"
      data-point={POINT_ORDER[index]}
      variants={containerV}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: '-12% 0px -12% 0px' }}
    >
      <motion.span className="tl-dot" variants={itemV} aria-hidden="true" />
      {/* tl-body 包住文字内容（点保持在外做时间轴标记）：移动端可给它加卡片衬底，
          且它紧贴内容高度，不含 tl-entry 用于排布的大 padding。
          用普通 div（非 motion）：framer 变体经 React context 穿透它，叶子元素仍是
          tl-entry 的直接 stagger 子级，入场动画与包裹前完全一致。 */}
      <div className="tl-body">
        <motion.div className="tl-period" variants={itemV}>
          {entry.period}
        </motion.div>
        <motion.div className="tl-head" variants={itemV}>
          {entry.logo && (
            <span className="tl-logo-chip">
              <img src={entry.logo.src} alt={entry.logo.alt} loading="lazy" />
            </span>
          )}
          <h3 className="tl-place">{entry.place}</h3>
        </motion.div>
        {entry.role && (
          <motion.div className="tl-role" variants={itemV}>
            {entry.role}
          </motion.div>
        )}
        {entry.points && (
          <motion.ul className="tl-points" variants={itemV}>
            {entry.points.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </motion.ul>
        )}
        {entry.groups && entry.groups.map((g, i) => <Group key={i} group={g} />)}
      </div>
    </motion.div>
  )
}

export default function Resume({ lang }: { lang: 'en' | 'zh' }) {
  const data = RESUME[lang]
  return (
    <section className="resume" lang={lang}>
      <motion.h2
        className="resume-title"
        initial={{ opacity: 0, y: 20 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: '-10% 0px' }}
        transition={{ duration: 0.7, ease: EASE }}
      >
        {data.title}
      </motion.h2>
      <div className="timeline">
        {data.entries.map((e, i) => (
          <Entry key={i} entry={e} index={i} />
        ))}
      </div>
    </section>
  )
}
