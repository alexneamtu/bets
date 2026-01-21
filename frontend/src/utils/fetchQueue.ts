type FetchTask<T> = {
  id: string;
  execute: () => Promise<T>;
  resolve: (value: T) => void;
  reject: (error: unknown) => void;
};

class FetchQueue {
  private queue: FetchTask<unknown>[] = [];
  private processing = false;
  private delayMs: number;

  constructor(delayMs = 200) {
    this.delayMs = delayMs;
  }

  async enqueue<T>(id: string, execute: () => Promise<T>): Promise<T> {
    return new Promise((resolve, reject) => {
      // Remove any existing task with same ID (prevent duplicates)
      this.queue = this.queue.filter((task) => task.id !== id);

      this.queue.push({
        id,
        execute,
        resolve: resolve as (value: unknown) => void,
        reject,
      });

      this.processQueue();
    });
  }

  cancel(id: string): void {
    this.queue = this.queue.filter((task) => task.id !== id);
  }

  private async processQueue(): Promise<void> {
    if (this.processing || this.queue.length === 0) return;

    this.processing = true;

    while (this.queue.length > 0) {
      const task = this.queue.shift();
      if (!task) break;

      try {
        const result = await task.execute();
        task.resolve(result);
      } catch (error) {
        task.reject(error);
      }

      // Delay between requests to avoid overwhelming the server
      if (this.queue.length > 0) {
        await new Promise((resolve) => setTimeout(resolve, this.delayMs));
      }
    }

    this.processing = false;
  }
}

// Singleton instance for auto-fetch analysis requests
export const analysisQueue = new FetchQueue(300);
