export interface QimenData {
  qimen: {
    solar_term: string;
    dun_type: string;
    ju_number: number;
    yuan: string;
    date: string;
    time: string;
    xun_shou: string;
    earth_plate: Record<string, string>;
    star_plate: Record<string, string>;
    door_plate: Record<string, string>;
    god_plate: Record<string, string>;
  };
  strategies: Strategy[];
  stats: {
    chiSquareP: number;
    pAdjusted: number;
    cramersV: number;
  };
  disclaimer: string;
  processLog?: { step: number; label: string; desc: string; elapsed_ms: number }[];
}

export interface NumberDetailDimension {
  name: string;
  /** 维度数值：整数频次或浮点权重/得分 */
  value: number;
  desc: string;
}

export interface NumberDetail {
  number: string;
  score: number;
  dimensions: NumberDetailDimension[];
  source: string;
}

export interface NumberDetails {
  red: NumberDetail[];
  blue: NumberDetail[];
}

export interface Strategy {
  group: number;
  strategyName: string;
  strategy: string;
  red: string[];
  blue: string[];
  confidence: "high" | "medium" | "low";
  reason: string;
  explanation: string;
  numberDetails: NumberDetails;
}

export interface SavedPrediction {
  id: number;
  date: string;
  lotteryType: string;
  qimen: QimenData['qimen'];
  strategies: Strategy[];
  stats: QimenData['stats'];
  savedAt: string;
}

export interface StrategyHitResult {
  group: number;
  strategyName: string;
  predictedReds: string[];
  predictedBlues: string[];
  redHits: string[];
  blueHits: string[];
  redHitCount: number;
  blueHitCount: number;
  totalHitCount: number;
}

export interface ReviewSummary {
  id: number;
  reviewType: 'auto' | 'manual';
  bestStrategyGroup: number;
  bestStrategyName: string;
  bestHitCount: number;
  totalRedHits: number;
  totalBlueHits: number;
  reviewSummary: string;
  createdAt: string;
}

export interface LotteryResult {
  drawNo: string;
  reds: string[];
  blues: string[];
}

export interface SavedPredictionWithResult extends SavedPrediction {
  result?: LotteryResult;
  strategyHits?: StrategyHitResult[];
  review?: ReviewSummary;
}

export interface ReviewDashboardData {
  totalPredictions: number;
  matchedCount: number;
  avgRedHits: number;
  avgBlueHits: number;
}

export interface StrategyStats {
  group: number;
  strategyName: string;
  totalPeriods: number;
  avgRedHits: number;
  avgBlueHits: number;
  avgTotalHits: number;
}

export interface TrendPoint {
  drawDate: string;
  drawNo: string;
  values: Record<number, number>;
}

export interface DimensionStats {
  dimensionValue: string;
  periodCount: number;
  avgRedHits: number;
  avgBlueHits: number;
  avgTotalHits: number;
}

export interface ReviewDetail {
  id: number;
  predictionId: number;
  drawDate: string;
  lotteryType: string;
  drawNo: string;
  reviewType: 'auto' | 'manual';
  dunType: string;
  juNumber: number;
  dunJu: string;
  strategies: Strategy[];
  strategyHits: StrategyHitResult[];
  bestStrategyGroup: number;
  bestStrategyName: string;
  bestHitCount: number;
  totalRedHits: number;
  totalBlueHits: number;
  reviewSummary: string;
  createdAt: string;
}
