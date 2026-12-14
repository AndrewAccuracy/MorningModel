const topics = {
  "全部": "All",
  "全球金融": "Global Finance",
  "AI 产业": "AI Industry",
  "研究与安全": "Research & Safety",
  "中国经济": "China’s Economy",
  "月度主题": "Monthly Themes",
};

export const topicLabel = (topic, en) => en ? topics[topic] ?? topic : topic;
export const monthName = id => new Date(id.slice(0,7) + "-01").toLocaleString("en", {month:"short", timeZone:"UTC"});
export const countLabel = (n, word) => n + " " + word + (n === 1 ? "" : "s");
